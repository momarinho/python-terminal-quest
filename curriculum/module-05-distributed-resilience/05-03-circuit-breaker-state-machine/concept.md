## Thread-Safe Circuit Breaker State Machine

Retrying a broken upstream service on every request consumes worker threads and cascades latency across your whole stack. A **Circuit Breaker** stops calling a failing dependency so it can recover, while keeping concurrent threads unblocked.

### State Machine Contract (`breaker.py`)
1. **Configuration & Validation (`CircuitBreaker.__init__`)**:
   * `failure_threshold: int = 3` (must be `>= 1`, else raise `ValueError`)
   * `recovery_timeout: float = 30.0` (must be `>= 0`, else raise `ValueError`)
   * `half_open_max_calls: int = 1` (must be `>= 1`, else raise `ValueError`)
   * `clock: Callable[[], float] = time.monotonic` (injectable for deterministic testing)

2. **Three States (`CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]`)**:
   * **`CLOSED`**: Normal operation. Any success resets `_failure_count = 0`. Consecutive failures increment `_failure_count`; reaching `failure_threshold` trips to `OPEN` and records `opened_at = clock()`.
   * **`OPEN`**: Fast-fail immediately by raising `CircuitOpenError(RuntimeError)` without invoking `fn`. Once `(clock() - opened_at) >= recovery_timeout`, both `.state` and `.call(fn)` transition the breaker to `HALF_OPEN`.
   * **`HALF_OPEN`**: Allow at most `half_open_max_calls` concurrent probe calls; additional concurrent callers immediately receive `CircuitOpenError`. A successful probe transitions back to `CLOSED` (resetting `_failure_count = 0`); a failed probe immediately trips back to `OPEN` with a fresh `opened_at = clock()`.

3. **Lock-Release-Before-I/O Rule**:
   * Acquire `self._lock` **only** to inspect/transition state and reserve a `HALF_OPEN` probe slot.
   * **Release `self._lock` before executing `fn()`** so slow network I/O never blocks `.state` reads or concurrent fast-fails.
   * Re-acquire `self._lock` afterward to record the outcome (guarding against stale probe completions if another probe already re-opened the circuit).
