from __future__ import annotations

from decimal import Decimal

import pytest
from gateway import (
    AllProvidersFailedError,
    BudgetExceededError,
    ChatMessage,
    CostLedger,
    LlmGateway,
    ModelPricing,
    ProviderError,
    ProviderRoute,
    ProviderUsage,
    RateLimitExceededError,
    TenantRateLimiter,
    calculate_cost_usd,
    scrub_pii,
)


class FakeProvider:
    def __init__(self, responses: list[ProviderUsage | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[list[ChatMessage], int]] = []

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderUsage:
        self.calls.append((list(messages), max_output_tokens))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


PRICING_FAST = ModelPricing(input_per_1k=Decimal("0.001000"), output_per_1k=Decimal("0.002000"))
PRICING_BACKUP = ModelPricing(input_per_1k=Decimal("0.005000"), output_per_1k=Decimal("0.010000"))


def test_pii_scrubbing_and_decimal_cost() -> None:
    raw = "Auth Bearer secret-jwt-123 key sk-abcdef123456 email alice@acme.com cpf 123.456.789-00"
    cleaned = scrub_pii(raw)
    assert "secret-jwt-123" not in cleaned
    assert "sk-abcdef123456" not in cleaned
    assert "alice@acme.com" not in cleaned
    assert "123.456.789-00" not in cleaned
    assert "[TOKEN_REDACTED]" in cleaned
    assert "[API_KEY_REDACTED]" in cleaned
    assert "[EMAIL_REDACTED]" in cleaned
    assert "[GOV_ID_REDACTED]" in cleaned

    cost = calculate_cost_usd(250, 100, PRICING_FAST)
    assert isinstance(cost, Decimal)
    assert cost == Decimal("0.000450")


def test_fallback_cascade_and_fail_fast_non_retryable() -> None:
    primary = FakeProvider([ProviderError("primary", "429 rate limited", retryable=True, status_code=429)])
    backup = FakeProvider([ProviderUsage(text="recovered", output_tokens=20)])
    limiter = TenantRateLimiter(max_requests=5, window_seconds=10.0)
    ledger = CostLedger(tenant_cap_usd=Decimal("1.000000"))
    gw = LlmGateway(
        [
            ProviderRoute("primary", primary, PRICING_FAST),
            ProviderRoute("backup", backup, PRICING_BACKUP),
        ],
        limiter,
        ledger,
    )

    res = gw.complete(
        "t-1",
        "System for alice@acme.com",
        [ChatMessage("user", "Token sk-1234567890")],
        "Summarize",
        max_output_tokens=50,
    )
    assert res.provider == "backup"
    assert res.fallback_used is True
    assert res.text == "recovered"
    assert all("alice@acme.com" not in m.content for m in res.scrubbed_messages)
    assert all("sk-1234567890" not in m.content for m in res.scrubbed_messages)
    assert ledger.spent("t-1") == res.cost_usd

    bad_auth = FakeProvider([ProviderError("primary", "401 bad key", retryable=False, status_code=401)])
    untouched = FakeProvider([ProviderUsage(text="unused", output_tokens=5)])
    gw_fail_fast = LlmGateway(
        [
            ProviderRoute("primary", bad_auth, PRICING_FAST),
            ProviderRoute("backup", untouched, PRICING_BACKUP),
        ],
        limiter,
        ledger,
    )
    with pytest.raises(ProviderError):
        gw_fail_fast.complete("t-1", "sys", [], "hello", max_output_tokens=10)
    assert len(untouched.calls) == 0


def test_rate_limiter_sliding_window_and_budget_caps() -> None:
    clock = FakeClock(10.0)
    limiter = TenantRateLimiter(max_requests=2, window_seconds=5.0, clock=clock)
    ledger = CostLedger(tenant_cap_usd=Decimal("0.002000"))
    primary = FakeProvider(
        [
            ProviderUsage(text="one", output_tokens=10),
            ProviderUsage(text="two", output_tokens=10),
            ProviderUsage(text="three", output_tokens=10),
        ]
    )
    gw = LlmGateway(
        [ProviderRoute("primary", primary, PRICING_FAST)],
        limiter,
        ledger,
        max_request_cost_usd=Decimal("0.001000"),
    )

    gw.complete("t-rate", "sys", [], "hi", max_output_tokens=100)
    clock.now += 1.0
    gw.complete("t-rate", "sys", [], "hi", max_output_tokens=100)

    with pytest.raises(RateLimitExceededError):
        gw.complete("t-rate", "sys", [], "hi", max_output_tokens=100)

    clock.now += 5.0
    gw.complete("t-rate", "sys", [], "hi", max_output_tokens=100)

    with pytest.raises(BudgetExceededError):
        gw.complete("t-budget", "sys", [], "hi", max_output_tokens=1000)


def test_all_providers_failed_raises() -> None:
    limiter = TenantRateLimiter(max_requests=5, window_seconds=10.0)
    ledger = CostLedger(tenant_cap_usd=Decimal("1.000000"))
    p1 = FakeProvider([ProviderError("p1", "timeout", retryable=True)])
    p2 = FakeProvider([ProviderError("p2", "503", retryable=True, status_code=503)])
    gw = LlmGateway(
        [
            ProviderRoute("p1", p1, PRICING_FAST),
            ProviderRoute("p2", p2, PRICING_FAST),
        ],
        limiter,
        ledger,
    )
    with pytest.raises(AllProvidersFailedError):
        gw.complete("t-fail", "sys", [], "hi", max_output_tokens=10)
    assert ledger.spent("t-fail") == Decimal("0.000000")
