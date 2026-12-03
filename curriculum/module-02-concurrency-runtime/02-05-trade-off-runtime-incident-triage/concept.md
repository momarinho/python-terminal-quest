## Trade-Off Quiz: Production Runtime Incident Triage

Writing working code is half the job; diagnosing **why a Python runtime stalls, starves, or gets OOMKilled under 10x production traffic** is what earns trust in production.

Review these three real failure modes before jumping into the Bug Hunt (`02-06`):
1. **Exit Code 137 (`OOMKilled`):** Loading entire payloads into RAM across forked worker processes inside tight container `cgroups` limits instead of streaming lazily.
2. **Event-Loop Starvation:** Calling synchronous blocking I/O (`requests.get`, `time.sleep`, heavy CPU work) inside `async def` freezes the entire single-threaded loop.
3. **Unbounded Fan-Out & Hung Sockets:** Calling `asyncio.gather` on 5,000 items without an `asyncio.Semaphore` and strict connect/read timeouts exhausts file descriptors and pool slots.
