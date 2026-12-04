## HMAC-SHA256 Webhooks, Anti-Replay & Transactional DLQ Consumer

At-least-once delivery means external providers and internal relays **will** deliver duplicate events, out-of-order retries, and occasional malformed "poison" payloads. Before your handler mutates business state, you must authenticate the sender, block stale replays, enforce bounded jittered backoff (`next_retry_at`), deduplicate **inside the same ACID SQLite transaction** as your domain write, and quarantine poison messages without duplicating Dead-Letter records on redelivery.

### Contracts to Implement

#### 1. Inbound Webhook Security (`webhook.py`)
* `WebhookSecurityError(PermissionError)`: raised on invalid timestamp, expired/future replay timestamp, bad HMAC signature, or invalid JSON object payload.
* `sign_payload(secret: bytes, timestamp: int, raw_body: bytes) -> str`:
  * Compute HMAC-SHA256 over `f"{timestamp}.".encode() + raw_body` and return `"sha256=<hex_digest>"`.
* `WebhookSignatureVerifier(secret: bytes, max_age_seconds: int = 300, clock: Callable[[], float] = time.time)`:
  * `verify_and_parse(timestamp_header: str, signature_header: str, raw_body: bytes) -> dict[str, object]`:
    1. Parse `timestamp_header.strip()` as `int` (else raise `WebhookSecurityError`).
    2. Enforce `abs(clock() - ts) <= max_age_seconds` (else raise `WebhookSecurityError`).
    3. Verify `hmac.compare_digest(sign_payload(secret, ts, raw_body), signature_header.strip())` (else raise `WebhookSecurityError`).
    4. Decode UTF-8 JSON and confirm the root value is a `dict` (else raise `WebhookSecurityError`).

#### 2. Jittered Backoff, Transactional Deduplication & Persisted DLQ (`consumer.py`)
* `init_consumer_schema(conn: sqlite3.Connection) -> None` (schema provided in starter): creates SQLite tables `processed_events`, `event_retries`, and `dead_letter_events`.
* `compute_backoff_seconds(attempt: int, base_seconds: float = 0.5, cap_seconds: float = 8.0, jitter_fn: Callable[[float], float] | None = None) -> float`:
  * Validate `attempt >= 0`, `base_seconds >= 0`, and `cap_seconds >= 0` (else raise `ValueError`).
  * Compute the capped exponential upper bound `raw_delay = float(min(cap_seconds, base_seconds * (2**attempt)))`.
  * When `jitter_fn` is `None`, return `raw_delay`. When `jitter_fn` is provided, invoke `jitter_fn(raw_delay)` and clamp the returned float to `[0.0, raw_delay]` so injected jitter never produces negative delays or exceeds `cap_seconds`.
* `EventConsumer(conn: sqlite3.Connection, handler: Callable[[sqlite3.Connection, str, dict[str, object]], None], max_attempts: int = 3, base_backoff: float = 0.5, cap_backoff: float = 8.0, jitter_fn: Callable[[float], float] | None = None, clock: Callable[[], float] = time.time)`:
  * Validate `max_attempts >= 1` (`ValueError`), `base_backoff >= 0` (`ValueError`), and `cap_backoff >= 0` (`ValueError`).
  * Expose SQLite-backed properties `processed_ids -> set[str]` (from `processed_events`), `dlq -> list[DeadLetterRecord]` (ordered by `rowid ASC` from `dead_letter_events`), `next_retry_at(event_id: str) -> float | None` (from `event_retries`), and `retry_delays: dict[str, list[float]]`.
  * `consume(event_id: str, payload: dict[str, object]) -> ConsumeOutcome` (`"PROCESSED" | "DUPLICATE" | "RETRY" | "DLQ"`):
    1. **Persisted Deduplication:** If `event_id` exists in `processed_events`, return `"DUPLICATE"` without calling `handler`.
    2. **Idempotent Quarantine:** If `event_id` already exists in `dead_letter_events`, return `"DLQ"` without calling `handler` or inserting a duplicate DLQ row.
    3. **Cooldown Enforcement (`next_retry_at`):** If `event_id` exists in `event_retries` and `clock() < next_retry_at`, return `"RETRY"` immediately without calling `handler`, incrementing `attempts`, or appending to `retry_delays`.
    4. **Atomic Handler + Dedup Commit:** Inside one `with self._conn:` transaction, insert `(event_id, clock())` into `processed_events`, delete any stale row in `event_retries` for `event_id`, and invoke `handler(self._conn, event_id, payload)` (which executes domain SQL writes on `self._conn` without committing separately). On success, both the dedup record and domain writes commit atomically and `consume` returns `"PROCESSED"`.
    5. **Rollback + Retry / DLQ Persistence:** If `handler` raises `Exception as exc`, the failed `with self._conn:` transaction rolls back both `processed_events` and any partial domain writes from `handler`. Then, in a fresh `with self._conn:` transaction, increment `attempts = prev_attempts + 1`:
       * If `attempts >= max_attempts`: delete `event_retries` for `event_id`, insert `dead_letter_events (event_id, payload_json, attempts, reason, quarantined_at)` with canonical JSON and `str(exc)`, and return `"DLQ"`.
       * Otherwise: compute `delay = compute_backoff_seconds(attempts - 1, base_backoff, cap_backoff, jitter_fn)`, append `delay` to `retry_delays[event_id]`, upsert `event_retries` with `next_retry_at = clock() + delay`, `last_delay = delay`, and `last_error = str(exc)`, and return `"RETRY"`.
* `WebhookIngress(verifier: WebhookSignatureVerifier, consumer: EventConsumer)`:
  * `handle_delivery(timestamp_header: str, signature_header: str, raw_body: bytes) -> ConsumeOutcome`: verify and parse the payload, require a non-empty string `"event_id"` key (raise `WebhookSecurityError` if missing/blank), and pass `(event_id.strip(), payload)` to `consumer.consume(...)`.
