## Briefing: CPython GIL, Event-Loop Starvation & Runtime Discipline

Concurrency bugs in production Python rarely stem from syntax—they come from putting the wrong workload on the wrong execution model or shipping unbounded I/O without timeouts or backpressure.

### Track 1 Concurrency Cheat Sheet
1. **GIL Reality Check:**
   * **`ThreadPoolExecutor`:** Best for blocking **I/O** (legacy DB drivers, blocking SDKs) where threads release the GIL while waiting on sockets. Protect shared state with `threading.Lock()`.
   * **`ProcessPoolExecutor`:** Best for **CPU-bound** Python loops (hashing, parsing, PDF/image rendering) that need true multi-core execution via top-level picklable functions.
   * **`asyncio` (`TaskGroup` + `Semaphore`):** Best for **high-fanout non-blocking I/O** (`httpx.AsyncClient`). Never swallow `asyncio.CancelledError`, never block the loop synchronously (`await asyncio.to_thread(...)` if unavoidable), and always release semaphores via `async with`.

2. **Measure Memory & Latency Before Guessing:**
   * Use `tracemalloc` (respecting `tracemalloc.is_tracing()`) and `cProfile` before rewriting code, and separate **connect** vs **read** timeout phases on every external socket boundary.
