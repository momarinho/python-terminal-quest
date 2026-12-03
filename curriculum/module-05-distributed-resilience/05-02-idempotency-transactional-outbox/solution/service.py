from __future__ import annotations

import hashlib
import json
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
    canonical = json.dumps(
        {
            "amount_cents": amount_cents,
            "currency": currency.upper(),
            "customer_id": customer_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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
        key = idempotency_key.strip()
        if not key:
            raise EmptyIdempotencyKeyError("idempotency_key must not be empty")
        if amount_cents <= 0:
            raise ValueError("amount_cents must be positive")

        normalized_currency = currency.upper()
        payload_hash = compute_payload_sha256(customer_id, amount_cents, normalized_currency)

        with self._conn:
            existing = self._conn.execute(
                "SELECT payload_hash, invoice_id, event_id FROM idempotency_keys WHERE key = ?",
                (key,),
            ).fetchone()
            if existing is not None:
                if str(existing["payload_hash"]) != payload_hash:
                    raise IdempotencyConflictError(
                        f"Idempotency key '{key}' already bound to a different payload"
                    )
                return InvoiceResult(
                    invoice_id=str(existing["invoice_id"]),
                    event_id=str(existing["event_id"]),
                    replayed=True,
                )

            event_id = f"evt-{invoice_id}"
            payload_json = json.dumps(
                {
                    "amount_cents": amount_cents,
                    "currency": normalized_currency,
                    "customer_id": customer_id,
                    "invoice_id": invoice_id,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            self._conn.execute(
                """
                INSERT INTO invoices (id, customer_id, amount_cents, currency, status)
                VALUES (?, ?, ?, ?, 'ISSUED')
                """,
                (invoice_id, customer_id, amount_cents, normalized_currency),
            )
            self._conn.execute(
                """
                INSERT INTO outbox_events (
                    id, aggregate_type, aggregate_id, event_type, payload_json, status
                )
                VALUES (?, ?, ?, ?, ?, 'PENDING')
                """,
                (event_id, "invoice", invoice_id, "InvoiceIssued", payload_json),
            )
            self._conn.execute(
                """
                INSERT INTO idempotency_keys (key, payload_hash, invoice_id, event_id)
                VALUES (?, ?, ?, ?)
                """,
                (key, payload_hash, invoice_id, event_id),
            )
        return InvoiceResult(invoice_id=invoice_id, event_id=event_id, replayed=False)
