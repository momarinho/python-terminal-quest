from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Protocol

_CENT = Decimal("0.01")


class PricingError(RuntimeError):
    """Raised when quote validation, tier routing, or sink recording fails."""


@dataclass(frozen=True, slots=True)
class ChargeQuote:
    gross: Decimal
    fee: Decimal
    net: Decimal
    rate: Decimal
    tags: tuple[str, ...] = ()


class QuoteSinkProtocol(Protocol):
    def record(self, topic: str, payload: dict[str, object]) -> str: ...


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


def quote_and_record(
    sink: QuoteSinkProtocol,
    amount_str: str,
    rule: dict[str, object],
    *,
    override_rate: Decimal | None = None,
    tags: list[str] | None = None,
) -> tuple[ChargeQuote, str]:
    """Compute exact Decimal ChargeQuote, record via Protocol sink, and chain errors as PricingError."""
    try:
        amount = Decimal(amount_str).quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PricingError(f"Invalid amount: {amount_str!r}") from exc

    if amount <= 0:
        raise PricingError(f"Amount must be positive, got {amount}")

    if override_rate is not None:
        if not (Decimal("0") <= override_rate < Decimal("1")):
            raise PricingError("override_rate must be in [0, 1)")
        rate = override_rate
    else:
        try:
            rate = resolve_tier_rate(rule)
        except ValueError as exc:
            raise PricingError(f"Invalid pricing rule: {rule!r}") from exc

    fee = (amount * rate).quantize(_CENT, rounding=ROUND_HALF_UP)
    net = amount - fee
    quote = ChargeQuote(
        gross=amount,
        fee=fee,
        net=net,
        rate=rate,
        tags=tuple(tags) if tags is not None else (),
    )
    payload: dict[str, object] = {
        "gross": str(quote.gross),
        "fee": str(quote.fee),
        "net": str(quote.net),
        "rate": str(quote.rate),
        "tags": list(quote.tags),
    }
    try:
        receipt = sink.record("pricing.quotes", payload)
    except Exception as exc:
        raise PricingError("Failed to record pricing quote") from exc
    return quote, receipt
