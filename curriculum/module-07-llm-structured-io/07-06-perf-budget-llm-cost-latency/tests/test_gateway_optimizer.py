from decimal import Decimal

import pytest
from gateway_optimizer import (
    BackendResponse,
    BudgetExceededError,
    ChatMessage,
    GatewayRequest,
    OptimizedGateway,
    TransientBackendError,
)


class FakeClock:
    def __init__(self, start: float = 10.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class ScriptedBackend:
    def __init__(
        self,
        name: str,
        *,
        input_per_1k: Decimal,
        output_per_1k: Decimal,
        latency_ms: float,
        fail_until_call: int = 0,
    ) -> None:
        self.name = name
        self.input_per_1k = input_per_1k
        self.output_per_1k = output_per_1k
        self.latency_ms = latency_ms
        self.fail_until_call = fail_until_call
        self.calls = 0
        self.last_input_chars = 0

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> BackendResponse:
        self.calls += 1
        self.last_input_chars = sum(len(m.content) for m in messages)
        if self.calls <= self.fail_until_call:
            raise TransientBackendError(f"{self.name} timeout", latency_ms=120.0)
        return BackendResponse(
            text=f"{self.name}:{messages[-1].content}",
            output_tokens=min(40, max_output_tokens),
            latency_ms=self.latency_ms,
        )


def test_trims_history_and_isolates_tenant_cache() -> None:
    clock = FakeClock()
    primary = ScriptedBackend(
        "primary",
        input_per_1k=Decimal("0.002"),
        output_per_1k=Decimal("0.006"),
        latency_ms=15.0,
    )
    fallback = ScriptedBackend(
        "fallback",
        input_per_1k=Decimal("0.004"),
        output_per_1k=Decimal("0.010"),
        latency_ms=35.0,
    )
    gateway = OptimizedGateway(primary, fallback, cache_ttl_sec=60.0, clock=clock)

    bloated_history = [
        ChatMessage(role="user", content="X" * 4000),
        ChatMessage(role="assistant", content="Y" * 4000),
        ChatMessage(role="user", content="recent question"),
    ]
    req_a = GatewayRequest(
        tenant_id="tenant-a",
        system_prompt="Be concise.",
        history=bloated_history,
        query="How do I rotate keys?",
        max_input_tokens=40,
        max_output_tokens=40,
    )
    first = gateway.handle(req_a)
    assert first.cache_hit is False
    assert first.input_tokens <= 40

    second = gateway.handle(req_a)
    assert second.cache_hit is True
    assert second.cost_usd == Decimal("0.000000")
    assert primary.calls == 1

    req_b = GatewayRequest(
        tenant_id="tenant-b",
        system_prompt="Be concise.",
        history=bloated_history,
        query="How do I rotate keys?",
        max_input_tokens=40,
        max_output_tokens=40,
    )
    third = gateway.handle(req_b)
    assert third.cache_hit is False
    assert primary.calls == 2

    with pytest.raises(BudgetExceededError):
        gateway.handle(
            GatewayRequest(
                tenant_id="tenant-a",
                system_prompt="Too long " * 30,
                history=[],
                query="Ask",
                max_input_tokens=10,
            )
        )


def test_meets_usd_and_p95_latency_budgets_under_primary_outage() -> None:
    clock = FakeClock()
    primary = ScriptedBackend(
        "primary",
        input_per_1k=Decimal("0.002"),
        output_per_1k=Decimal("0.006"),
        latency_ms=15.0,
        fail_until_call=100,
    )
    fallback = ScriptedBackend(
        "fallback",
        input_per_1k=Decimal("0.004"),
        output_per_1k=Decimal("0.010"),
        latency_ms=30.0,
    )
    gateway = OptimizedGateway(
        primary,
        fallback,
        cache_ttl_sec=60.0,
        failure_threshold=2,
        recovery_timeout_sec=30.0,
        clock=clock,
    )

    bloated_history = [ChatMessage(role="user", content="Z" * 8000)]
    for idx in range(40):
        query = f"Status check {idx % 8}"
        res = gateway.handle(
            GatewayRequest(
                tenant_id="tenant-1",
                system_prompt="You are an SRE helper.",
                history=bloated_history,
                query=query,
                max_input_tokens=30,
                max_output_tokens=40,
            )
        )
        assert res.provider == "fallback"

    assert primary.calls == 2
    assert gateway.stats.cache_hits == 32
    assert gateway.stats.total_cost_usd <= Decimal("0.005000")
    assert gateway.stats.p95_latency_ms() <= 40.0
