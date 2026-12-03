## Boss Fight: Resilient Event Relay Engine

Integrate every resilience primitive from Module 5 into a production-grade **Resilient Event Relay Engine** across four clean modules:

1. **`outbox.py`** (schema provided): SQLite tables `idempotency_keys` and `outbox_events`.
2. **`idempotency.py`**:
   * `EmptyIdempotencyKeyError(ValueError)` and `IdempotencyConflictError(Exception)`.
   * `fingerprint_command(event_type: str, payload: dict[str, object]) -> str`: canonical JSON `{"event_type": event_type, "payload": payload}` (`sort_keys=True, separators=(",", ":")`) -> UTF-8 SHA-256 hex digest.
3. **`breaker.py`**:
   * Thread-safe `CircuitBreaker(failure_threshold=2, recovery_timeout=10.0, half_open_max_calls=1, clock=time.monotonic)` and `CircuitOpenError(RuntimeError)`.
   * Implements `CLOSED -> OPEN -> HALF_OPEN` transitions, enforces `half_open_max_calls`, and **releases `threading.Lock` before calling `fn()`** so slow I/O never stalls `.state` or concurrent callers.
4. **`engine.py`** (`entryFile`):
   * `ResilientRelayEngine(conn, transport, breaker, max_attempts=3, on_close=None)` (validating `max_attempts >= 1` -> `ValueError`).
   * **`submit_command(idempotency_key, event_type, payload) -> SubmitResult`**:
     * Rejects blank `idempotency_key.strip()` with `EmptyIdempotencyKeyError`.
     * Inside one `with self._conn:` transaction: replays `(event_id, replayed=True)` if key+fingerprint match, raises `IdempotencyConflictError` if fingerprint differs, else inserts `idempotency_keys` + `outbox_events` (`id=f"evt-{key}"`, `status='PENDING'`).
   * **`dispatch_pending(limit=50) -> DispatchReport`**:
     * Fetches `PENDING` rows ordered by `rowid ASC`. Before each row, checks `is_shutting_down`; if set, halts cleanly leaving remaining rows untouched in `'PENDING'` and returns `stopped_early=True`.
     * Calls `self._breaker.call(...)` to invoke `self._transport.send(event_id, event_type, payload)`:
       * **`CircuitOpenError`**: increment `skipped_circuit_open`; leave row `'PENDING'` and `attempts` **unchanged** (never burn DLQ budget during an outage!).
       * **`Exception`**: increment `attempts`; mark `'DEAD_LETTER'` (`dead_lettered += 1`) when `attempts >= max_attempts`, else keep `'PENDING'` (`retried += 1`) with `last_error = str(exc)`.
       * **Success**: mark `'PUBLISHED'`, increment `attempts`, clear `last_error`, increment `published`.
   * **Clean Shutdown (`request_shutdown()`, `close()`, context manager)**:
     * `request_shutdown()` sets a `threading.Event` (`is_shutting_down` becomes `True`).
     * `close()` (and `__exit__`) invokes `on_close()` at most once and marks `is_closed = True`.
