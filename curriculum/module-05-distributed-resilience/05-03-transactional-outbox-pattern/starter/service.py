from __future__ import annotations

import sqlite3


class InvoiceService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def issue_invoice(self, invoice_id: str, customer_id: str, amount_cents: int) -> str:
        """Persist invoice (status='ISSUED') + outbox_events (id=f'evt-{invoice_id}') atomically and return event_id."""
        # TODO: Validate amount_cents > 0, then inside one `with self._conn:` transaction insert:
        # - invoices(..., status='ISSUED')
        # - outbox_events(id=f"evt-{invoice_id}", aggregate_type='invoice', aggregate_id=invoice_id,
        #                 event_type='InvoiceIssued', payload_json=..., status='PENDING')
        raise NotImplementedError("TODO: issue_invoice with atomic outbox write")
