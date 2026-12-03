from __future__ import annotations

import sqlite3
from dataclasses import dataclass


class EmptyIdempotencyKeyError(ValueError):
    """Raised when a mutating command omits a non-empty idempotency key."""


class IdempotencyConflictError(Exception):
    """Raised when the same idempotency key is reused with a different payload."""


@dataclass(frozen=True)
class InvoiceResult:
    invoice_id: str
    event_id: str
    replayed: bool = False


def compute_payload_sha256(customer_id: str, amount_cents: int, currency: str) -> str:
    """Return canonical SHA-256 hex digest for (customer_id, amount_cents, currency.upper())."""
    # TODO: Use json.dumps(..., sort_keys=True, separators=(",", ":")) and hashlib.sha256
    raise NotImplementedError("TODO: compute canonical SHA-256 payload fingerprint")


class InvoiceOutboxService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def issue_invoice(
        self,
        idempotency_key: str,
        invoice_id: str,
        customer_id: str,
        amount_cents: int,
        currency: str = "USD",
    ) -> InvoiceResult:
        """Persist invoice, PENDING outbox event, and idempotency record atomically."""
        # TODO:
        # 1. Strip idempotency_key (raise EmptyIdempotencyKeyError if blank) and validate amount_cents > 0
        # 2. Compute payload SHA-256 fingerprint
        # 3. Inside `with self._conn:`, check idempotency_keys (replay if hash matches, raise IdempotencyConflictError if different)
        # 4. Insert invoices (status='ISSUED'), outbox_events (id=f'evt-{invoice_id}', event_type='InvoiceIssued', status='PENDING'),
        #    and idempotency_keys atomically
        raise NotImplementedError("TODO: implement atomic issue_invoice with outbox")
