from __future__ import annotations

import threading
from collections.abc import Iterator
from decimal import Decimal

import pytest
from gateway import (
    IdempotencyConflictError,
    ResilientAiGateway,
)
from ledger import (
    BudgetExceededError,
    ChatMessage,
    CostLedger,
    ModelPricing,
    RateLimitExceededError,
    TenantRateLimiter,
)
from router import (
    NoAvailableProviderError,
    ProviderCallError,
    ProviderEndpoint,
    ProviderUsage,
)


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class ClosableStream(Iterator[str]):
    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens
        self._idx = 0
        self.closed = False

    def __iter__(self) -> ClosableStream:
        return self

    def __next__(self) -> str:
        if self._idx >= len(self._tokens):
            raise StopIteration
        tok = self._tokens[self._idx]
        self._idx += 1
        return tok

    def close(self) -> None:
        self.closed = True


class FakeServingProvider:
    def __init__(
        self,
        completions: list[ProviderUsage | Exception] | None = None,
        streams: list[ClosableStream | Exception] | None = None,
    ) -> None:
        self._completions = list(completions or [])
        self._streams = list(streams or [])
        self.timeouts_seen: list[tuple[float, float]] = []
        self.last_messages: list[ChatMessage] = []

    def complete(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int,
        *,
        connect_timeout: float,
        read_timeout: float,
    ) -> ProviderUsage:
        self.last_messages = list(messages)
        self.timeouts_seen.append((connect_timeout, read_timeout))
        item = self._completions.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def stream_tokens(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int,
        *,
        connect_timeout: float,
        read_timeout: float,
    ) -> Iterator[str]:
        self.last_messages = list(messages)
        self.timeouts_seen.append((connect_timeout, read_timeout))
        item = self._streams.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


PRICING_PRIMARY = ModelPricing(Decimal("0.001000"), Decimal("0.002000"))
PRICING_BACKUP = ModelPricing(Decimal("0.003000"), Decimal("0.006000"))


def test_boss_gateway_fallback_circuit_breaker_and_idempotency() -> None:
    clock = FakeClock(10.0)
    primary = FakeServingProvider(
        completions=[
            ProviderCallError("primary", "503", retryable=True, status_code=503),
            ProviderCallError("primary", "503", retryable=True, status_code=503),
            ProviderUsage(text="primary-recovered", output_tokens=10),
        ]
    )
    backup = FakeServingProvider(
        completions=[
            ProviderUsage(text="backup-1", output_tokens=10),
            ProviderUsage(text="backup-2", output_tokens=10),
            ProviderUsage(text="backup-3", output_tokens=10),
        ]
    )
    limiter = TenantRateLimiter(max_requests=10, window_seconds=60.0, clock=clock)
    ledger = CostLedger(tenant_cap_usd=Decimal("1.000000"))
    gw = ResilientAiGateway(
        [
            ProviderEndpoint("primary", primary, PRICING_PRIMARY, connect_timeout_sec=1.5, read_timeout_sec=8.0),
            ProviderEndpoint("backup", backup, PRICING_BACKUP, connect_timeout_sec=2.0, read_timeout_sec=12.0),
        ],
        limiter,
        ledger,
        failure_threshold=2,
        recovery_timeout_sec=15.0,
        idempotency_ttl_sec=60.0,
        clock=clock,
    )

    r1 = gw.complete(
        "acme",
        "System key sk-secret12345",
        [],
        "Email alice@acme.com",
        idempotency_key="idem-1",
    )
    assert r1.provider == "backup"
    assert r1.fallback_used is True
    assert r1.idempotency_hit is False
    assert primary.timeouts_seen == [(1.5, 8.0)]
    assert backup.timeouts_seen == [(2.0, 12.0)]
    assert all("sk-secret12345" not in m.content for m in r1.scrubbed_messages)
    assert all("alice@acme.com" not in m.content for m in r1.scrubbed_messages)

    # Idempotency replay does not re-charge ledger or invoke providers
    r1_replay = gw.complete(
        "acme",
        "System key sk-secret12345",
        [],
        "Email alice@acme.com",
        idempotency_key="idem-1",
    )
    assert r1_replay.idempotency_hit is True
    assert r1_replay.cost_usd == r1.cost_usd
    assert ledger.spent("acme") == r1.cost_usd

    with pytest.raises(IdempotencyConflictError):
        gw.complete("acme", "System", [], "Different query", idempotency_key="idem-1")

    # Second failure trips primary breaker OPEN; third call skips primary completely
    r2 = gw.complete("acme", "sys", [], "q2")
    assert r2.provider == "backup"
    assert gw.breaker_state("primary") == "OPEN"

    r3 = gw.complete("acme", "sys", [], "q3")
    assert r3.provider == "backup"
    assert len(primary.timeouts_seen) == 2

    # Advance past recovery_timeout_sec -> HALF_OPEN probe succeeds -> CLOSED
    clock.now += 15.0
    assert gw.breaker_state("primary") == "HALF_OPEN"
    r4 = gw.complete("acme", "sys", [], "q4")
    assert r4.provider == "primary"
    assert gw.breaker_state("primary") == "CLOSED"

    m = gw.metrics()
    assert m.total_requests == 5
    assert m.idempotency_hits == 1
    assert m.fallback_completions == 3
    assert m.total_cost_usd == ledger.spent("acme")


def test_boss_gateway_rate_limit_budget_and_non_blocking_breaker() -> None:
    clock = FakeClock(0.0)
    entered = threading.Event()
    release = threading.Event()

    class BlockingPrimary(FakeServingProvider):
        def complete(
            self,
            messages: list[ChatMessage],
            max_output_tokens: int,
            *,
            connect_timeout: float,
            read_timeout: float,
        ) -> ProviderUsage:
            entered.set()
            release.wait(timeout=2.0)
            return ProviderUsage(text="ok", output_tokens=5)

    limiter = TenantRateLimiter(max_requests=2, window_seconds=10.0, clock=clock)
    ledger = CostLedger(tenant_cap_usd=Decimal("0.001000"))
    gw = ResilientAiGateway(
        [ProviderEndpoint("primary", BlockingPrimary(), PRICING_PRIMARY)],
        limiter,
        ledger,
        max_request_cost_usd=Decimal("0.000600"),
    )

    out: list[str] = []
    t = threading.Thread(
        target=lambda: out.append(gw.complete("t1", "sys", [], "hi", max_output_tokens=10).text)
    )
    t.start()
    assert entered.wait(timeout=1.0)
    # Concurrent tenant is not blocked by any lock held across I/O
    with pytest.raises(BudgetExceededError):
        gw.complete("t2", "sys", [], "hi", max_output_tokens=1000)
    release.set()
    t.join(timeout=2.0)
    assert out == ["ok"]

    gw.complete("t1", "sys", [], "second", max_output_tokens=10)
    with pytest.raises(RateLimitExceededError):
        gw.complete("t1", "sys", [], "third", max_output_tokens=10)


def test_boss_gateway_sse_streaming_and_disconnect_cleanup() -> None:
    s1 = ClosableStream(["Hello", " world", "!"])
    s2 = ClosableStream(["one", "two", "three"])
    primary = FakeServingProvider(
        streams=[
            ProviderCallError("primary", "503", retryable=True),
            s2,
        ]
    )
    backup = FakeServingProvider(streams=[s1])
    limiter = TenantRateLimiter(max_requests=5, window_seconds=10.0)
    ledger = CostLedger(tenant_cap_usd=Decimal("1.000000"))
    gw = ResilientAiGateway(
        [
            ProviderEndpoint("primary", primary, PRICING_PRIMARY),
            ProviderEndpoint("backup", backup, PRICING_BACKUP),
        ],
        limiter,
        ledger,
    )

    frames = list(gw.stream_completion("t-sse", "sys", [], "hi"))
    assert len(frames) == 4
    assert '"provider": "backup"' in frames[0]
    assert "data: [DONE]" in frames[3]
    assert s1.closed is True

    checks = 0

    def disconnect_after_one() -> bool:
        nonlocal checks
        checks += 1
        return checks > 1

    cut_frames = list(
        gw.stream_completion("t-sse", "sys", [], "hi", is_disconnected=disconnect_after_one)
    )
    assert len(cut_frames) == 1
    assert s2.closed is True

    all_down = FakeServingProvider(
        completions=[ProviderCallError("down", "503", retryable=True)]
    )
    gw_down = ResilientAiGateway(
        [ProviderEndpoint("down", all_down, PRICING_PRIMARY)],
        limiter,
        ledger,
    )
    with pytest.raises(NoAvailableProviderError):
        gw_down.complete("t-sse", "sys", [], "hi")
