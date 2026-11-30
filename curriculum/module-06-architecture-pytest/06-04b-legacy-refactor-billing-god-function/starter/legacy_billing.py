from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Legacy globals: every caller silently shares and mutates the same process-wide state.
_LEDGER: list[dict[str, object]] = []
_PROMO_CACHE: dict[str, Decimal] = {
    "WELCOME10": Decimal("0.10"),
    "VIP20": Decimal("0.20"),
}


class BillingError(Exception):
    """Raised when invoice validation or promo evaluation fails."""


def process_legacy_invoice(
    customer_id: str,
    amount_str: str,
    promo_code: str | None = None,
    *,
    clock: Callable[[], datetime] | None = None,
    repo: object | None = None,
) -> dict[str, object]:
    """Monolithic legacy invoice processor with global state and hardcoded clock."""
    _ = (clock, repo)
    cleaned_id = customer_id.strip()
    if not cleaned_id:
        raise BillingError("Customer ID must not be blank")

    try:
        subtotal = Decimal(amount_str).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise BillingError(f"Invalid amount: {amount_str!r}") from exc

    if subtotal <= 0:
        raise BillingError(f"Amount must be positive, got {subtotal}")

    normalized_promo = promo_code.strip().upper() if promo_code is not None else ""
    if not normalized_promo:
        rate = Decimal("0.00")
        promo_label = "NONE"
    elif normalized_promo in _PROMO_CACHE:
        rate = _PROMO_CACHE[normalized_promo]
        promo_label = normalized_promo
    else:
        raise BillingError(f"Unknown promo code: {promo_code!r}")

    discount = (subtotal * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = subtotal - discount

    # Hardcoded wall-clock access makes deterministic testing impossible without patching.
    now_iso = datetime.now(UTC).isoformat()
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

    # Global side effect couples unrelated calls and leaks state across runs.
    _LEDGER.append(record)
    return record


def dump_legacy_ledger() -> list[dict[str, object]]:
    """Expose raw mutable ledger references (legacy anti-pattern)."""
    return _LEDGER
