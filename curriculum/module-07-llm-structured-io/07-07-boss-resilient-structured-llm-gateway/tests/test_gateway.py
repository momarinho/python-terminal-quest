from collections.abc import Iterator
from decimal import Decimal

import pytest
from gateway import (
    ResilientLlmGateway,
    StructuredRepairExhaustedError,
    StructuredTriage,
)
from router import (
    NoAvailableProviderError,
    ProviderCallError,
    ProviderEndpoint,
    ProviderUsage,
)
from sanitizer import (
    BudgetExceededError,
    ChatMessage,
    ModelPricing,
)


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class ScriptedEndpointClient:
    def __init__(
        self,
        name: str,
        *,
        responses: list[ProviderUsage | ProviderCallError] | None = None,
        stream_chunks: list[str] | None = None,
        stream_error_before: ProviderCallError | None = None,
    ) -> None:
        self.name = name
        self._responses = list(responses or [])
        self._stream_chunks = list(stream_chunks or [])
        self._stream_error_before = stream_error_before
        self.seen_messages: list[list[ChatMessage]] = []
        self.stream_closed = False

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderUsage:
        self.seen_messages.append(list(messages))
        idx = min(len(self.seen_messages) - 1, len(self._responses) - 1)
        item = self._responses[idx]
        if isinstance(item, ProviderCallError):
            raise item
        return item

    def stream_tokens(self, messages: list[ChatMessage], max_output_tokens: int) -> Iterator[str]:
        self.seen_messages.append(list(messages))
        if self._stream_error_before is not None:
            raise self._stream_error_before
        try:
            yield from self._stream_chunks
        finally:
            self.stream_closed = True


def test_scrubbing_trimming_fallback_repair_and_decimal_ledger() -> None:
    clock = FakeClock()
    pricing_a = ModelPricing(input_per_1k=Decimal("0.010"), output_per_1k=Decimal("0.020"))
    pricing_b = ModelPricing(input_per_1k=Decimal("0.020"), output_per_1k=Decimal("0.040"))

    bad_json = '```json\n{"severity": "urgent", "summary": "ok", "retryable": "yes", "actions": []}\n```'
    good_json = (
        'Analysis:\n```json\n'
        '{"severity": "critical", "summary": "DB primary connection exhaustion", '
        '"retryable": false, "actions": ["Failover replica", "Throttle batch jobs"]}\n```'
    )
    primary_client = ScriptedEndpointClient(
        "primary",
        responses=[ProviderCallError("primary", "503 unavailable", retryable=True, status_code=503)],
    )
    secondary_client = ScriptedEndpointClient(
        "secondary",
        responses=[
            ProviderUsage(text=bad_json, output_tokens=25),
            ProviderUsage(text=good_json, output_tokens=30),
        ],
    )
    gw = ResilientLlmGateway(
        [
            ProviderEndpoint("primary", primary_client, pricing_a),
            ProviderEndpoint("secondary", secondary_client, pricing_b),
        ],
        failure_threshold=1,
        recovery_timeout_sec=30.0,
        clock=clock,
    )

    history = [
        ChatMessage(role="user", content="Very old turn " * 200),
        ChatMessage(role="assistant", content="Recent Authorization: Bearer tok_abc123456"),
    ]
    res = gw.complete_structured(
        system_prompt="Help ana@acme.io with key sk-secretKey998877",
        history=history,
        current_query="CPF 123.456.789-00 triggered 503",
        schema=StructuredTriage,
        max_input_tokens=60,
        max_retries=2,
        max_request_cost_usd=Decimal("0.050000"),
    )

    assert res.provider == "secondary"
    assert res.fallback_used is True
    assert res.attempts == 2
    assert res.data.severity == "critical"
    assert gw.breaker_state("primary") == "OPEN"
    assert gw.ledger_total_usd == res.total_cost_usd
    assert res.total_cost_usd > Decimal("0.000000")

    joined = "\n".join(m.content for m in secondary_client.seen_messages[0])
    assert "ana@acme.io" not in joined
    assert "sk-secretKey998877" not in joined
    assert "123.456.789-00" not in joined
    assert "tok_abc123456" not in joined
    assert "Very old turn" not in joined


def test_budget_exhaustion_repair_exhaustion_and_non_retryable() -> None:
    pricing = ModelPricing(input_per_1k=Decimal("0.010"), output_per_1k=Decimal("0.020"))
    broken = ScriptedEndpointClient(
        "primary",
        responses=[ProviderUsage(text='{"severity": "bad"}', output_tokens=100)],
    )
    gw = ResilientLlmGateway([ProviderEndpoint("primary", broken, pricing)])

    with pytest.raises(BudgetExceededError):
        gw.complete_structured(
            system_prompt="System prompt",
            history=[],
            current_query="Check outage",
            schema=StructuredTriage,
            max_request_cost_usd=Decimal("0.001000"),
            max_retries=2,
        )

    broken_all = ScriptedEndpointClient("primary", responses=[ProviderUsage(text="no json", output_tokens=10)])
    gw2 = ResilientLlmGateway([ProviderEndpoint("primary", broken_all, pricing)])
    with pytest.raises(StructuredRepairExhaustedError):
        gw2.complete_structured(
            system_prompt="Sys",
            history=[],
            current_query="Check",
            schema=StructuredTriage,
            max_retries=1,
        )

    non_retry = ScriptedEndpointClient(
        "primary",
        responses=[ProviderCallError("primary", "400 invalid", retryable=False, status_code=400)],
    )
    backup = ScriptedEndpointClient("backup", responses=[ProviderUsage(text="{}", output_tokens=1)])
    gw3 = ResilientLlmGateway(
        [
            ProviderEndpoint("primary", non_retry, pricing),
            ProviderEndpoint("backup", backup, pricing),
        ]
    )
    with pytest.raises(ProviderCallError):
        gw3.complete_structured(
            system_prompt="Sys",
            history=[],
            current_query="Check",
            schema=StructuredTriage,
        )
    assert len(backup.seen_messages) == 0


def test_sse_streaming_scrubs_falls_back_bills_ledger_and_cancels() -> None:
    pricing = ModelPricing(input_per_1k=Decimal("0.010"), output_per_1k=Decimal("0.020"))
    failing_primary = ScriptedEndpointClient(
        "primary",
        stream_error_before=ProviderCallError("primary", "503 down", retryable=True),
    )
    healthy_secondary = ScriptedEndpointClient("secondary", stream_chunks=["t1", "t2", "t3"])
    gw = ResilientLlmGateway(
        [
            ProviderEndpoint("primary", failing_primary, pricing),
            ProviderEndpoint("secondary", healthy_secondary, pricing),
        ],
        failure_threshold=1,
    )

    frames = list(
        gw.stream_sse(
            system_prompt="Ops alice@acme.io",
            history=[],
            current_query="Stream status",
        )
    )
    assert len(frames) == 4
    assert "event: token" in frames[0]
    assert "event: done" in frames[-1]
    assert healthy_secondary.stream_closed is True
    assert gw.ledger_total_usd > Decimal("0.000000")
    assert all("alice@acme.io" not in m.content for m in healthy_secondary.seen_messages[0])

    cancelled: list[str] = []
    long_stream = ScriptedEndpointClient("secondary", stream_chunks=["a", "b", "c"])
    gw_cancel = ResilientLlmGateway([ProviderEndpoint("secondary", long_stream, pricing)])
    gen = gw_cancel.stream_sse(
        system_prompt="Sys",
        history=[],
        current_query="Stream",
        on_cancel=cancelled.append,
    )
    first = next(gen)
    assert '"a"' in first
    gen.close()
    assert long_stream.stream_closed is True
    assert cancelled == ["secondary"]
    assert gw_cancel.ledger_total_usd > Decimal("0.000000")

    gw_none = ResilientLlmGateway([ProviderEndpoint("primary", failing_primary, pricing)])
    with pytest.raises(NoAvailableProviderError):
        list(gw_none.stream_sse(system_prompt="Sys", history=[], current_query="Hi"))
