## Bug Hunt: Async Connection Pool Starvation & Swallowed Timeouts

Inspect `incident.log` and `client.py`. There are **no `# TODO` stubs**—the existing `AsyncPoolClient` compiles cleanly and passes basic happy-path smoke runs, yet degrades in production under upstream latency spikes and task cancellations.

### The 3 Bugs to Isolate & Fix (`client.py`)

1. **Coarse Single Timeout (`connect_timeout` vs `read_timeout`):**
   * `fetch(url)` currently ignores `self.connect_timeout` and wraps `connect()` + `read()` under one coarse `asyncio.wait_for` budget without identifying which phase timed out.
   * **Contract:** Enforce `self.connect_timeout` around `await transport.connect(url)` first; if it times out, raise `PoolTimeoutError("connect", url)` (chained `from exc`). Then enforce `self.read_timeout` around `await transport.read(conn)` inside a `try/finally` that **always** calls `await transport.close(conn)` once connected; if read times out, raise `PoolTimeoutError("read", url)` (chained `from exc`).
   * **`asyncio.timeout` vs `asyncio.wait_for` Trade-Off:** Prefer Python 3.11+ `async with asyncio.timeout(...)` (consistent with `02-03` and `02-07`), which enforces the deadline inline on the current task without spawning an extra child `Task` per call and can cover multi-step phases. `asyncio.wait_for(aw, timeout=...)` wraps a coroutine in a child `Task` (useful only when isolating cancellation to a single child call or supporting `< 3.11`). Either mechanism satisfies this contract provided both phases have separate budgets and chain `PoolTimeoutError`.

2. **Semaphore Slot Leak on Failure:**
   * Manually calling `await self._semaphore.acquire()` and releasing only after `read()` completes leaks slots whenever `connect()`, `read()`, or `TimeoutError` raises—starving all future callers (`available_slots` drops to `0`).
   * **Contract:** Acquire concurrency capacity via `async with self._semaphore:` so slots are guaranteed to return to `self.available_slots` on success, failure, and cancellation.

3. **Swallowed `CancelledError` & Silent Error Masking:**
   * Catching `BaseException` inside `fetch()` swallows `asyncio.CancelledError` AND turns failed reads/errors into fake `{"url": url, "ok": True, "body": ""}` payloads!
   * **Contract:** `fetch(url)` must return `{"url": url, "ok": True, "body": body}` on success, **never** catch `asyncio.CancelledError` (let cancellation propagate immediately), and let `PoolTimeoutError` / transport `Exception`s propagate cleanly. Meanwhile, `fetch_many(urls)` captures non-cancellation per-URL failures as `{"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"}` and re-raises `asyncio.CancelledError`.
