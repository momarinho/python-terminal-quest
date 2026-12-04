## Pools & `tracemalloc` Memory Discipline

Match workload type to executor and measure memory impact without breaking outer profilers:

### Contract (`runtime_pools.py`)
1. **`sha256_hex(text: str) -> str`:** top-level picklable function returning lowercase hex SHA-256 of UTF-8 `text`.
2. **`ThreadSafeCounter(initial: int = 0)`:** wraps `_value` with `threading.Lock()` exposing thread-safe `increment(delta: int = 1) -> int`, atomic `reset() -> int` (returning previous value and setting to `0`), and thread-safe `.value` property.
3. **`run_io_batch[T](tasks: list[Callable[[], T]], max_workers: int = 4) -> list[T]`:** executes tasks via `ThreadPoolExecutor` returning results in **input order** (return `[]` when empty).
4. **`run_io_batch_resilient[T](tasks: list[Callable[[], T]], fallback: T, max_workers: int = 4) -> tuple[list[T], int]`:** executes concurrently, substituting `fallback` on task `Exception` and returning `(results, error_count)`.
5. **`hash_payloads_parallel(payloads: list[str], max_workers: int = 2) -> list[str]`:** runs `sha256_hex` across `ProcessPoolExecutor`.
6. **`profile_memory_peak[T](fn: Callable[[], T]) -> dict[str, object]`:** checks `already = tracemalloc.is_tracing()`, starts or calls `tracemalloc.reset_peak()`, runs `fn()`, reads `(current_bytes, peak_bytes) = tracemalloc.get_traced_memory()`, stops `tracemalloc` in `finally:` **only if** this call started it, and returns `{"result": result, "current_bytes": current_bytes, "peak_bytes": peak_bytes}`.
