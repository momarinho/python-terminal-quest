from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def resolve_tier_rate(rule: dict[str, object]) -> Decimal:
    """Resolve exact Decimal rate via structural match/case with bool-safe int guard."""
    _ = rule
    raise NotImplementedError("Implement resolve_tier_rate")


def quote_charge(
    amount_str: str,
    rule: dict[str, object],
    *,
    override_rate: Decimal | None = None,
    tags: list[str] | None = None,
) -> dict[str, object]:
    """Compute exact Decimal gross, fee, net, rate, and defensive tags list."""
    _ = (ROUND_HALF_UP, InvalidOperation, amount_str, rule, override_rate, tags)
    raise NotImplementedError("Implement quote_charge")
