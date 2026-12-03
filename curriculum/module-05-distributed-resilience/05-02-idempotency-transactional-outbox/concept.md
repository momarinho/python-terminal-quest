## Idempotency Keys (SHA-256) & Atomic Transactional Outbox

Calling an external broker right after `COMMIT` introduces a dual-write race: if the broker fails or the process crashes between the two writes, your database records an invoice while downstream systems never see the event. Meanwhile, client retries without idempotency keys risk issuing duplicate invoices.

### Contracts to Implement

#### 1. Canonical Payload Fingerprint (`service.py`)
* **`compute_payload_sha256(customer_id: str, amount_cents: int, currency: str) -> str`**:
  * Serialize `{"amount_cents": amount_cents, "currency": currency.upper(), "customer_id": customer_id}` using canonical JSON (`sort_keys=True, separators=(",", ":")`) and return its UTF-8 `hashlib.sha256(...).hexdigest()`.
* Exceptions & Result DTO:
  * `EmptyIdempotencyKeyError(ValueError)`: raised when `idempotency_key.strip()` is empty.
  * `IdempotencyConflictError(Exception)`: raised when the same stripped `idempotency_key` is reused with a different SHA-256 payload fingerprint.
  * `InvoiceResult(invoice_id: str, event_id: str, replayed: bool = False)`

#### 2. Atomic Invoice + Outbox Write (`InvoiceOutboxService.issue_invoice`)
* Signature: `issue_invoice(self, idempotency_key: str, invoice_id: str, customer_id: str, amount_cents: int, currency: str = "USD") -> InvoiceResult`
* Validate `idempotency_key.strip()` is non-empty (`EmptyIdempotencyKeyError`) and `amount_cents > 0` (`ValueError`).
* Inside a single atomic SQLite transaction (`with self._conn:`):
  1. Look up `key` in `idempotency_keys`:
     * If present and `payload_hash` differs, raise `IdempotencyConflictError`.
     * If present and `payload_hash` matches, return `InvoiceResult(invoice_id=..., event_id=..., replayed=True)` without creating duplicate rows.
  2. Otherwise derive `event_id = f"evt-{invoice_id}"`, insert into `invoices` (`status = 'ISSUED'`), insert into `outbox_events` (`id = event_id`, `aggregate_type = 'invoice'`, `aggregate_id = invoice_id`, `event_type = 'InvoiceIssued'`, canonical `payload_json`, `status = 'PENDING'`), and insert into `idempotency_keys (key, payload_hash, invoice_id, event_id)`.
  3. Because all three writes share one transaction, any `sqlite3.IntegrityError` (e.g., colliding `invoice_id`) rolls back everything cleanly.

#### 3. Outbox Relay (`relay.py`)
* `OutboxRelay.flush_pending(self, limit: int = 50) -> tuple[int, int]`:
  * Query `outbox_events` where `status = 'PENDING'` ordered by `rowid ASC` up to `limit`.
  * For each row, decode `payload_json` and invoke `self._broker.publish(event_type, payload)` **outside** any open write transaction.
  * On success: mark `status = 'PUBLISHED'`, increment `attempts`, clear `last_error = ''`, and increment `published_count`.
  * On `Exception as exc`: keep `status = 'PENDING'`, increment `attempts`, store `last_error = str(exc)`, and increment `failed_count`.
  * Return `(published_count, failed_count)`.
