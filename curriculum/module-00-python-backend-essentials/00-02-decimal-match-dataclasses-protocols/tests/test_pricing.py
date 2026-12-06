from dataclasses import FrozenInstanceError
from decimal import Decimal, InvalidOperation

import pytest
from pricing import ChargeQuote, PricingError, quote_and_record, resolve_tier_rate


class FakeQuoteSink:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.recorded: list[tuple[str, dict[str, object]]] = []

    def record(self, topic: str, payload: dict[str, object]) -> str:
        if self.fail:
            raise ConnectionError("sink offline")
        self.recorded.append((topic, payload))
        return f"rcpt-{len(self.recorded)}"


def test_match_case_routing_and_bool_guard() -> None:
    assert resolve_tier_rate({"tier": "enterprise", "volume": 120_000}) == Decimal("0.0125")
    assert resolve_tier_rate({"tier": "enterprise", "volume": True}) == Decimal("0.0175")
    assert resolve_tier_rate({"tier": "growth", "high_risk": True}) == Decimal("0.0350")
    assert resolve_tier_rate({"tier": "growth"}) == Decimal("0.0250")
    assert resolve_tier_rate({"tier": "starter"}) == Decimal("0.0290")
    with pytest.raises(ValueError):
        resolve_tier_rate({"tier": "unknown"})


def test_quote_and_record_frozen_dataclass_and_protocol() -> None:
    sink = FakeQuoteSink()
    quote, receipt = quote_and_record(
        sink,
        "1000.00",
        {"tier": "enterprise", "volume": 200_000},
        tags=["priority"],
    )
    assert receipt == "rcpt-1"
    assert isinstance(quote, ChargeQuote)
    assert quote.gross == Decimal("1000.00")
    assert quote.fee == Decimal("12.50")
    assert quote.net == Decimal("987.50")
    assert quote.rate == Decimal("0.0125")
    assert quote.tags == ("priority",)
    assert sink.recorded == [
        (
            "pricing.quotes",
            {
                "gross": "1000.00",
                "fee": "12.50",
                "net": "987.50",
                "rate": "0.0125",
                "tags": ["priority"],
            },
        )
    ]

    with pytest.raises(FrozenInstanceError):
        quote.fee = Decimal("0.00")  # type: ignore[misc]

    quote_b, _ = quote_and_record(sink, "100.00", {"tier": "starter"}, override_rate=Decimal("0.05"))
    assert quote_b.fee == Decimal("5.00")
    assert quote_b.tags == ()


def test_validation_and_exception_chaining() -> None:
    with pytest.raises(PricingError) as parse_exc:
        quote_and_record(FakeQuoteSink(), "bad", {"tier": "starter"})
    assert isinstance(parse_exc.value.__cause__, InvalidOperation)

    for bad_amount in ("0", "0.00", "-10.00", "0.004"):
        with pytest.raises(PricingError):
            quote_and_record(FakeQuoteSink(), bad_amount, {"tier": "starter"})

    with pytest.raises(PricingError) as rule_exc:
        quote_and_record(FakeQuoteSink(), "10.00", {"tier": "unknown"})
    assert isinstance(rule_exc.value.__cause__, ValueError)

    for bad_rate in (Decimal("-0.01"), Decimal("1"), Decimal("1.25")):
        with pytest.raises(PricingError):
            quote_and_record(FakeQuoteSink(), "100.00", {"tier": "starter"}, override_rate=bad_rate)

    with pytest.raises(PricingError) as sink_exc:
        quote_and_record(FakeQuoteSink(fail=True), "10.00", {"tier": "starter"})
    assert isinstance(sink_exc.value.__cause__, ConnectionError)
