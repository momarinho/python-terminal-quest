## Concept: Structured Concurrency (`asyncio.TaskGroup`, `asyncio.timeout`, & `except*`)

Classic `asyncio.create_task()` + `asyncio.gather()` can leave orphaned background tasks running if one task raises or times out. Python 3.11+ solves this with **structured concurrency** and **exception groups** (PEP 654):

### `asyncio.TaskGroup`, `asyncio.timeout`, & `ExceptionGroup` / `except*`
* `async with asyncio.TaskGroup() as tg:` waits for **all** spawned tasks to finish; if any task raises an unhandled error, `TaskGroup` automatically cancels sibling tasks and raises an `ExceptionGroup` containing the task failures.
* `async with asyncio.timeout(seconds):` cancels awaited work cleanly with `TimeoutError` when a deadline expires. Note the scope distinction: an outer `asyncio.timeout(...)` wrapping a `TaskGroup` raises a plain `TimeoutError` if the overall budget expires, whereas a `TimeoutError` raised *inside* a child task is bundled into the `TaskGroup`'s `ExceptionGroup`.
* **PEP 654 `except*`:** Unlike `except ExceptionGroup:`, `except* SomeError as eg:` splits a raised `ExceptionGroup` by exception type—handling expected subgroups while automatically re-raising any unhandled exception types as a narrowed `ExceptionGroup`.
* Never call blocking `time.sleep(...)` inside an `async def` coroutine—use `await asyncio.sleep(...)` so the event loop stays responsive.
* **Testing async code:** Production suites commonly use `pytest-asyncio` (with `asyncio_mode = "strict"` and explicit async fixtures), while standalone offline tests can also drive coroutines deterministically via `asyncio.run(...)`.

```python
import asyncio

async def poll_weather_stations(coros: list, timeout_sec: float) -> list[str]:
    results: list[str] = []
    async with asyncio.timeout(timeout_sec):
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(c()) for c in coros]
    for task in tasks:
        results.append(task.result())
    return results

async def sync_caches(jobs: list) -> list[str]:
    try:
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(job()) for job in jobs]
        return [task.result() for task in tasks]
    except* OSError as eg:
        return [f"io-error:{exc}" for exc in eg.exceptions]
```

### Challenge (`async_orchestrator.py`)
1. **`run_strict_taskgroup(task_fns, overall_timeout) -> list[T]`:**
   * Validate `overall_timeout > 0` (raise `ValueError` otherwise); return `[]` if `task_fns` is empty.
   * Wrap `asyncio.TaskGroup()` inside `asyncio.timeout(overall_timeout)` and return results in input order.
   * Let `TimeoutError` propagate if `overall_timeout` expires, and let `ExceptionGroup` propagate (with sibling tasks cancelled) if any task fails.
2. **`run_resilient_batch(task_fns, per_task_timeout) -> list[dict[str, T | str | None]]`:**
   * Validate `per_task_timeout > 0` (raise `ValueError` otherwise); return `[]` if `task_fns` is empty.
   * Run all tasks concurrently in `asyncio.TaskGroup()`, isolating each task inside a helper wrapped with `asyncio.timeout(per_task_timeout)` so failures do not cancel siblings.
   * Return dicts in input order: `{"ok": value, "error": None}` on success, `{"ok": None, "error": "timeout"}` on `TimeoutError`, or `{"ok": None, "error": str(exc)}` on `Exception`. Never swallow `asyncio.CancelledError`.
3. **`run_classified_taskgroup(task_fns) -> dict[str, object]`:**
   * Return `{"results": [], "value_errors": [], "timeouts": 0}` if `task_fns` is empty.
   * Run all `task_fns` inside `asyncio.TaskGroup()` and handle expected failures using PEP 654 `except* ValueError` and `except* TimeoutError`.
   * On full success, return `{"results": [results_in_input_order], "value_errors": [], "timeouts": 0}`.
   * If only `ValueError` and/or `TimeoutError` occurred, return `{"results": [], "value_errors": [str(exc) ...], "timeouts": <count>}` (where `"value_errors"` lists the string messages from the `ValueError` subgroup and `"timeouts"` is the count of `TimeoutError` exceptions caught).
   * Any other exception types (such as `RuntimeError`) must **not** be caught and will propagate out as a narrowed `ExceptionGroup`.
