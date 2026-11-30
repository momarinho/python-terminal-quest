## Bug Hunt: Async Connection Pool Starvation & Swallowed Timeouts

Inspect `incident.log` and `client.py`. There are **no `# TODO` stubs**—the existing `AsyncPoolClient` compiles cleanly and passes basic happy-path smoke runs, yet degrades in production under upstream latency spikes and task cancellations.

### The 3 Bugs to Isolate & Fix (`client.py`)

1. **Coarse Single Timeout (`connect_timeout` vs `read_timeout`):**
   * `fetch(url)` currently ignores `self.connect_timeout` and wraps `connect()` + `read()` under one coarse budget without identifying which phase timed out.
   * **Contract:** Enforce `asyncio.wait_for(transport.connect(url), timeout=self.connect_timeout)` first; if it times out, raise `PoolTimeoutError("connect", url)` (chained `from exc`). Then enforce `asyncio.wait_for(transport.read(conn), timeout=self.read_timeout)` inside a `try/finally` that **always** calls `await transport.close(conn)`; if read times out, raise `PoolTimeoutError("read", url)` (chained `from exc`).

2. **Semaphore Slot Leak on Failure:**
   * Manually calling `await self._semaphore.acquire()` and releasing only after `read()` completes leaks slots whenever `connect()`, `read()`, or `TimeoutError` raises—starving all future callers (`available_slots` drops to `0`).
   * **Contract:** Acquire concurrency capacity via `async with self._semaphore:` so slots are guaranteed to return to `self.available_slots` on success, failure, and cancellation.

3. **Swallowed `CancelledError` & Silent Error Masking:**
   * Catching `BaseException` inside `fetch()` swallows `asyncio.CancelledError` AND turns failed reads/errors into fake `{"url": url, "ok": True, "body": ""}` payloads!
   * **Contract:** `fetch(url)` must **never** catch `asyncio.CancelledError` (let cancellation propagate immediately) and must let `PoolTimeoutError` / transport `Exception`s propagate cleanly (while `fetch_many(urls)` captures non-cancellation per-URL failures as `{"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"}` and re-raises `asyncio.CancelledError`).
