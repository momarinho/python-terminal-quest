# Circuit Breaker State Machine

When a downstream payment or search dependency goes brown (hanging 10s per request), blind retries exhaust your worker threads and cascade the outage upstream. A **Circuit Breaker** fast-fails immediately once a threshold is breached.

## Three States

1. **`CLOSED` (Normal):** Traffic flows through. Consecutive failures increment `failure_count`; any success resets `failure_count = 0`. When `failure_count >= failure_threshold`, transition to `OPEN` and record `opened_at = clock()`.
2. **`OPEN` (Fast-Fail):** Calls immediately raise `CircuitOpenError` without touching the upstream dependency. Once `clock() - opened_at >= recovery_timeout`, transition to `HALF_OPEN`.
3. **`HALF_OPEN` (Probe):** Allow at most `half_open_max_calls` trial call(s). If the probe succeeds, close the circuit (`CLOSED`, `failure_count = 0`). If the probe fails, trip immediately back to `OPEN` and reset `opened_at = clock()`.

## Injectable Monotonic Clock for Deterministic Testing

Never call `time.sleep()` inside unit tests. Inject `clock: Callable[[], float] = time.monotonic` so tests advance virtual time instantaneously:

```python
now = 100.0
gate = RateWindow(clock=lambda: now)
now += 31.0  # Instant simulated cooldown!
```

## Thread-Safe 3-Step `threading.Lock()` Execution Lifecycle

Do **not** hold `self._lock` while calling `fn()` (blocking I/O under a lock serializes every worker thread!):
1. **Acquire lock (pre-call check):** Check state (`OPEN -> HALF_OPEN` if `clock() - opened_at >= recovery_timeout`), raise `CircuitOpenError` if still `OPEN` or `_half_open_in_flight >= half_open_max_calls`, and if `HALF_OPEN`, increment `_half_open_in_flight += 1` before releasing the lock.
2. **Execute outside lock:** Invoke `result = fn()`.
3. **Re-acquire lock (post-call transition):** In `HALF_OPEN`, decrement `_half_open_in_flight` and transition either to `CLOSED` (resetting failures on success) or immediately back to `OPEN` (`opened_at = clock()` on failure); in `CLOSED`, reset `failure_count = 0` on success or increment `failure_count` and trip to `OPEN` when `failure_count >= failure_threshold`.
