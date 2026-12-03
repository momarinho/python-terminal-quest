from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_CENT = Decimal("0.01")


def resolve_tier_rate(rule: dict[str, object]) -> Decimal:
    """Resolve exact Decimal rate via structural match/case with bool-safe int guard."""
    match rule:
        case {"tier": "enterprise", "volume": int(vol)} if (
            not isinstance(vol, bool) and vol >= 100_000
        ):
            return Decimal("0.0125")
        case {"tier": "enterprise"}:
            return Decimal("0.0175")
        case {"tier": "growth", "high_risk": True}:
            return Decimal("0.0350")
        case {"tier": "growth"}:
            return Decimal("0.0250")
        case {"tier": "starter"}:
            return Decimal("0.0290")
        case _:
            raise ValueError(f"Unsupported rule: {rule!r}")


def quote_charge(
    amount_str: str,
    rule: dict[str, object],
    *,
    override_rate: Decimal | None = None,
    tags: list[str] | None = None,
) -> dict[str, object]:
    """Compute exact Decimal gross, fee, net, rate, and defensive tags list."""
    try:
        amount = Decimal(amount_str).quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid amount: {amount_str!r}") from exc

    if amount <= 0:
        raise ValueError(f"Amount must be positive, got {amount}")

    if override_rate is not None:
        if not (Decimal("0") <= override_rate < Decimal("1")):
            raise ValueError("override_rate must be in [0, 1)")
        rate = override_rate
    else:
        rate = resolve_tier_rate(rule)

    fee = (amount * rate).quantize(_CENT, rounding=ROUND_HALF_UP)
    net = amount - fee
    return {
        "gross": amount,
        "fee": fee,
        "net": net,
        "rate": rate,
        "tags": list(tags) if tags is not None else [],
    }
