## HMAC-SHA256 Webhooks, Anti-Replay & Idempotent DLQ Consumer

At-least-once delivery means external providers and internal relays **will** deliver duplicate events, out-of-order retries, and occasional malformed "poison" payloads. Before your handler touches state, you must authenticate the sender, block stale replays, deduplicate by `event_id`, bound retry delays, and isolate poison messages.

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

#### 2. Bounded Backoff, Idempotent Consumer & DLQ (`consumer.py`)
* `compute_backoff_seconds(attempt: int, base_seconds: float = 0.5, cap_seconds: float = 8.0) -> float`:
  * Validate `attempt >= 0` (else raise `ValueError`) and return `float(min(cap_seconds, base_seconds * (2**attempt)))`.
* `EventConsumer(handler, max_attempts: int = 3, base_backoff: float = 0.5, cap_backoff: float = 8.0)`:
  * Validate `max_attempts >= 1` (`ValueError`). Track `processed_ids: set[str]`, `dlq: list[DeadLetterRecord]`, and `retry_delays: dict[str, list[float]]`.
  * `consume(event_id: str, payload: dict[str, object]) -> ConsumeOutcome` (`"PROCESSED" | "DUPLICATE" | "RETRY" | "DLQ"`):
    * Return `"DUPLICATE"` if `event_id` is already in `processed_ids` without calling `handler`.
    * Run `handler(event_id, payload)`. On success, add `event_id` to `processed_ids` and return `"PROCESSED"`.
    * On `Exception as exc`, increment attempt count for `event_id`: if `attempts >= max_attempts`, append `DeadLetterRecord(event_id, dict(payload), attempts, str(exc))` to `dlq` and return `"DLQ"`; otherwise append `compute_backoff_seconds(attempts - 1, base_backoff, cap_backoff)` to `retry_delays[event_id]` and return `"RETRY"`.
* `WebhookIngress(verifier: WebhookSignatureVerifier, consumer: EventConsumer)`:
  * `handle_delivery(timestamp_header: str, signature_header: str, raw_body: bytes) -> ConsumeOutcome`: verify and parse the payload, require a non-empty string `"event_id"` key (raise `WebhookSecurityError` if missing/blank), and pass `(event_id, payload)` to `consumer.consume(...)`.
