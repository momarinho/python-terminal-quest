from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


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
    """Resolve exact Decimal rate via structural match/case with bool-safe int guard.

    Cases:
    - {"tier": "enterprise", "volume": int(vol)} with not isinstance(vol, bool) and vol >= 100_000 -> Decimal("0.0125")
    - {"tier": "enterprise"} -> Decimal("0.0175")
    - {"tier": "growth", "high_risk": True} -> Decimal("0.0350")
    - {"tier": "growth"} -> Decimal("0.0250")
    - {"tier": "starter"} -> Decimal("0.0290")
    - Otherwise raise ValueError.
    """
    raise NotImplementedError("Implement resolve_tier_rate")


def quote_and_record(
    sink: QuoteSinkProtocol,
    amount_str: str,
    rule: dict[str, object],
    *,
    override_rate: Decimal | None = None,
    tags: list[str] | None = None,
) -> tuple[ChargeQuote, str]:
    """Compute exact Decimal ChargeQuote, record via Protocol sink, and chain errors as PricingError."""
    raise NotImplementedError("Implement quote_and_record")
