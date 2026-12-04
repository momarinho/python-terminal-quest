## Boss Fight: Resilient Event Relay Engine

Integrate every resilience primitive from Module 5 into a production-grade **Resilient Event Relay Engine** across four clean modules:

1. **`outbox.py`** (schema provided): SQLite tables `idempotency_keys` and `outbox_events` (including `next_retry_at REAL NOT NULL DEFAULT 0.0`).
2. **`idempotency.py`**:
   * `EmptyIdempotencyKeyError(ValueError)` and `IdempotencyConflictError(Exception)`.
   * `fingerprint_command(event_type: str, payload: dict[str, object]) -> str`: canonical JSON `{"event_type": event_type, "payload": payload}` (`sort_keys=True, separators=(",", ":")`) -> UTF-8 SHA-256 hex digest.
3. **`breaker.py`**:
   * Thread-safe `CircuitBreaker(failure_threshold=2, recovery_timeout=10.0, half_open_max_calls=1, clock=time.monotonic)` and `CircuitOpenError(RuntimeError)`.
   * Implements `CLOSED -> OPEN -> HALF_OPEN` transitions, enforces `half_open_max_calls`, and **releases `threading.Lock` before calling `fn()`** so slow I/O never stalls `.state` or concurrent callers.
4. **`engine.py`** (`entryFile`):
   * `sign_webhook_payload(secret: bytes, timestamp: int, raw_body: bytes) -> str`: compute HMAC-SHA256 over `f"{timestamp}.".encode() + raw_body` and return `"sha256=<hex_digest>"`.
   * `compute_backoff_seconds(attempt: int, base_seconds: float = 0.5, cap_seconds: float = 8.0, jitter_fn: Callable[[float], float] | None = None) -> float`: validate `attempt >= 0`, `base_seconds >= 0`, `cap_seconds >= 0` (`ValueError`); compute `raw_delay = float(min(cap_seconds, base_seconds * (2**attempt)))`; if `jitter_fn` is provided, clamp `float(jitter_fn(raw_delay))` to `[0.0, raw_delay]`.
   * `Transport.send(event_id, event_type, payload, headers)`: receives outbound metadata headers.
   * `ResilientRelayEngine(conn, transport, breaker, max_attempts=3, on_close=None, *, base_backoff=0.5, cap_backoff=8.0, jitter_fn=None, signing_secret=None, drain_timeout_sec=0.25, clock=time.time)`:
     * Validate `max_attempts >= 1`, `drain_timeout_sec >= 0`, `base_backoff >= 0`, and `cap_backoff >= 0` (`ValueError`).
   * **`submit_command(idempotency_key, event_type, payload) -> SubmitResult`**:
     * Rejects blank `idempotency_key.strip()` with `EmptyIdempotencyKeyError`.
     * Inside one `with self._conn:` transaction: replays `(event_id, replayed=True)` if key+fingerprint match, raises `IdempotencyConflictError` if fingerprint differs, else inserts `idempotency_keys` + `outbox_events` (`id=f"evt-{key}"`, `status='PENDING'`, `next_retry_at=0.0`).
   * **`dispatch_pending(limit=50) -> DispatchReport`**:
     * Fetches due `PENDING` rows (`status = 'PENDING' AND next_retry_at <= now`, where `now = clock()`) ordered by `rowid ASC` up to `limit`.
     * Before each row, checks `is_shutting_down`; if set, halts cleanly leaving remaining rows untouched in `'PENDING'` and sets `stopped_early=True`.
     * Builds `headers = {"X-Event-Id": event_id, "X-Event-Type": event_type}`. When `signing_secret` is configured (not `None`), sets `ts = int(clock())` and canonical UTF-8 `raw_body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")`, and adds `"X-Webhook-Timestamp": str(ts)` and `"X-Webhook-Signature": sign_webhook_payload(signing_secret, ts, raw_body)`.
     * Executes `self._breaker.call(...)` on a `daemon=True` worker thread with a completion `threading.Event` (never calling `self._conn` from the worker thread). Waits in short timed slices while neither `done_event` nor `_shutdown_event` is set; if shutdown fires mid-flight, waits up to `drain_timeout_sec` (monotonic).
     * If `drain_timeout_sec` expires before the in-flight send completes: increment `drain_timed_out`, set `stopped_early=True`, leave the row untouched in `'PENDING'` (`attempts` and `next_retry_at` unchanged), and break immediately.
     * Otherwise handles completion:
       * **`CircuitOpenError`**: increment `skipped_circuit_open`; leave row `'PENDING'`, `attempts`, and `next_retry_at` **unchanged** (never burn DLQ budget during an outage).
       * **`Exception`**: increment `attempts`; mark `'DEAD_LETTER'` (`dead_lettered += 1`) when `attempts >= max_attempts`, else keep `'PENDING'` (`retried += 1`) with `next_retry_at = clock() + compute_backoff_seconds(attempts - 1, base_backoff, cap_backoff, jitter_fn)` and `last_error = str(exc)`.
       * **Success**: mark `'PUBLISHED'`, increment `attempts`, clear `last_error`, increment `published`.
   * **Signals & Clean Shutdown (`install_signal_handlers`, `request_shutdown()`, `close()`, context manager)**:
     * `install_signal_handlers(sig: int = signal.SIGTERM)` registers `signal.signal(sig, ...)` to invoke `request_shutdown()`.
     * `request_shutdown()` sets a `threading.Event` (`is_shutting_down` becomes `True`).
     * `close()` (and `__exit__`) invokes `on_close()` at most once and marks `is_closed = True`.
