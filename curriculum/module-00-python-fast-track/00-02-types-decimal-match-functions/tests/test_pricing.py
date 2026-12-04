from decimal import Decimal, InvalidOperation

import pytest
from pricing import quote_charge, resolve_tier_rate


def test_match_case_routing_and_bool_guard() -> None:
    assert resolve_tier_rate({"tier": "enterprise", "volume": 120_000}) == Decimal("0.0125")
    assert resolve_tier_rate({"tier": "enterprise", "volume": True}) == Decimal("0.0175")
    assert resolve_tier_rate({"tier": "growth", "high_risk": True}) == Decimal("0.0350")
    assert resolve_tier_rate({"tier": "growth"}) == Decimal("0.0250")
    assert resolve_tier_rate({"tier": "starter"}) == Decimal("0.0290")
    with pytest.raises(ValueError):
        resolve_tier_rate({"tier": "unknown"})


def test_quote_charge_precision_tags_and_chaining() -> None:
    res_a = quote_charge("1000.00", {"tier": "enterprise", "volume": 200_000})
    assert res_a["fee"] == Decimal("12.50")
    assert res_a["net"] == Decimal("987.50")
    tags_a = res_a["tags"]
    assert isinstance(tags_a, list)
    tags_a.append("mutated")

    res_b = quote_charge("100.00", {"tier": "starter"}, override_rate=Decimal("0.05"))
    assert res_b["fee"] == Decimal("5.00")
    assert res_b["tags"] == []

    with pytest.raises(ValueError) as exc_info:
        quote_charge("bad", {"tier": "starter"})
    assert isinstance(exc_info.value.__cause__, InvalidOperation)


def test_quote_charge_rejects_non_positive_amount_and_invalid_override_rate() -> None:
    for bad_amount in ("0", "0.00", "-10.00", "0.004"):
        with pytest.raises(ValueError):
            quote_charge(bad_amount, {"tier": "starter"})

    zero_rate = quote_charge("100.00", {"tier": "starter"}, override_rate=Decimal("0"))
    assert zero_rate["fee"] == Decimal("0.00")
    assert zero_rate["net"] == Decimal("100.00")

    for bad_rate in (Decimal("-0.01"), Decimal("1"), Decimal("1.00"), Decimal("1.25")):
        with pytest.raises(ValueError):
            quote_charge("100.00", {"tier": "starter"}, override_rate=bad_rate)
