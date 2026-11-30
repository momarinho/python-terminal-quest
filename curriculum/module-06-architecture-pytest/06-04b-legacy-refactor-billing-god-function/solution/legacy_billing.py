from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Protocol

_CENT = Decimal("0.01")
_PROMO_RATES: dict[str, Decimal] = {
    "WELCOME10": Decimal("0.10"),
    "VIP20": Decimal("0.20"),
}


class BillingError(Exception):
    """Raised when invoice validation or promo evaluation fails."""


class InvoiceRepository(Protocol):
    """Port abstracting invoice persistence without global mutable state."""

    def save(self, record: dict[str, object]) -> None: ...

    def list_by_customer(self, customer_id: str) -> list[dict[str, object]]: ...


def _default_utc_clock() -> datetime:
    return datetime.now(UTC)


class InMemoryInvoiceRepository:
    """Thread-safe-by-isolation repository storing defensive copies of records."""

    def __init__(self) -> None:
        self._records: list[dict[str, object]] = []

    def save(self, record: dict[str, object]) -> None:
        self._records.append(dict(record))

    def list_by_customer(self, customer_id: str) -> list[dict[str, object]]:
        cleaned = customer_id.strip()
        return [dict(item) for item in self._records if item.get("customer_id") == cleaned]


class BillingService:
    """Decoupled billing service using explicit repository and clock injection."""

    def __init__(
        self,
        repo: InvoiceRepository,
        clock: Callable[[], datetime] = _default_utc_clock,
    ) -> None:
        self._repo = repo
        self._clock = clock

    def process_invoice(
        self,
        customer_id: str,
        amount_str: str,
        promo_code: str | None = None,
    ) -> dict[str, object]:
        cleaned_id = customer_id.strip()
        if not cleaned_id:
            raise BillingError("Customer ID must not be blank")

        try:
            subtotal = Decimal(amount_str).quantize(_CENT, rounding=ROUND_HALF_UP)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise BillingError(f"Invalid amount: {amount_str!r}") from exc

        if subtotal <= 0:
            raise BillingError(f"Amount must be positive, got {subtotal}")

        normalized_promo = promo_code.strip().upper() if promo_code is not None else ""
        if not normalized_promo:
            rate = Decimal("0.00")
            promo_label = "NONE"
        elif normalized_promo in _PROMO_RATES:
            rate = _PROMO_RATES[normalized_promo]
            promo_label = normalized_promo
        else:
            raise BillingError(f"Unknown promo code: {promo_code!r}")

        discount = (subtotal * rate).quantize(_CENT, rounding=ROUND_HALF_UP)
        total = subtotal - discount
        now_iso = self._clock().isoformat()
        receipt = f"{cleaned_id} | total={total:.2f} | promo={promo_label}"

        record: dict[str, object] = {
            "customer_id": cleaned_id,
            "subtotal": subtotal,
            "discount": discount,
            "total": total,
            "promo": promo_label,
            "recorded_at": now_iso,
            "receipt": receipt,
        }
        self._repo.save(record)
        return dict(record)


def process_legacy_invoice(
    customer_id: str,
    amount_str: str,
    promo_code: str | None = None,
    *,
    clock: Callable[[], datetime] | None = None,
    repo: InvoiceRepository | None = None,
) -> dict[str, object]:
    """Backward-compatible facade delegating cleanly to BillingService without globals."""
    service = BillingService(
        repo=repo if repo is not None else InMemoryInvoiceRepository(),
        clock=clock if clock is not None else _default_utc_clock,
    )
    return service.process_invoice(customer_id, amount_str, promo_code)
