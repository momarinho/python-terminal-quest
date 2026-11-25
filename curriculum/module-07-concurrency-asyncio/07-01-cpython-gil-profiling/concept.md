## Concept: CPython Internals, the GIL & Profiling (`tracemalloc` / `cProfile`)

Understanding how CPython manages memory and CPU threads prevents premature optimization and hidden bottlenecks.

### Refcounting, Cyclic GC & the GIL
* **Reference counting (`sys.getrefcount`):** Every `PyObject` frees immediately when its refcount hits `0`; Python's cyclic **Garbage Collector (`gc`)** breaks reference cycles (`a.ref = b; b.ref = a`).
* **The GIL (Global Interpreter Lock):** Serializes Python bytecode execution per process—meaning multi-threading shines for **I/O-bound** waits (releases the GIL during sockets/sleeps), while **CPU-bound** Python loops require multiprocessing (or C extensions like NumPy).

### Measuring Before Optimizing (`tracemalloc` & `cProfile`)
* Check `already = tracemalloc.is_tracing()` first: if already running (for example under a test harness), call `tracemalloc.reset_peak()` and do **not** call `tracemalloc.stop()` in `finally:`!
* `cProfile.Profile()` collects call stats around a block (`enable()` / `try: ... finally: disable()`), and `pstats.Stats(pr).stats` maps `(filename, lineno, func_name) -> (prim_calls, total_calls, tottime, cumtime, callers)`.

```python
import cProfile
import pstats
import tracemalloc

def snapshot_loop_cost() -> tuple[int, list[tuple[str, float]]]:
    was_on = tracemalloc.is_tracing()
    tracemalloc.reset_peak() if was_on else tracemalloc.start()
    pr = cProfile.Profile()
    pr.enable()
    try:
        data = [i * i for i in range(10_000)]
        _, peak = tracemalloc.get_traced_memory()
    finally:
        pr.disable()
        if not was_on:
            tracemalloc.stop()
    hot = [
        (fn_name, ct)
        for (_f, _ln, fn_name), (_cc, _nc, _tt, ct, _callers) in pstats.Stats(pr).stats.items()
    ]
    return peak, sorted(hot, key=lambda x: -x[1])[:3]
```

### Challenge
Implement `profile_memory_peak(fn)` (returning `{"result": ..., "current_bytes": ..., "peak_bytes": ...}`, resetting peak if `tracemalloc.is_tracing()` and stopping only if this call started it!) and `profile_top_functions(fn, limit=3)` (raising `ValueError` if `limit < 1`, returning top `(func_name, ncalls, cumtime)` sorted by `cumtime` desc via `cProfile.Profile` + `pstats.Stats.stats`) in `profiler_tools.py`.
