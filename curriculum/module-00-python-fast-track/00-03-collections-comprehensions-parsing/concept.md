## Fast-Track: Comprehensions, `Counter` & `deque(maxlen=...)`

Avoid quadratic `list.pop(0)` queues and verbose accumulation loops when Python's `collections` module gives O(1) primitives.

### Contract (`log_stats.py`)
Implement two utilities parsing `key=value` log lines formatted like `"level=ERROR service=auth msg=timeout"`:

1. **`summarize_service_errors(lines: list[str], top_k: int = 2) -> dict[str, object]`:**
   * Raise `ValueError` if `top_k < 1`.
   * Parse each line via whitespace splitting and `part.split("=", 1)` (ignore lines missing `level` or `service`).
   * Collect `unique_services`: sorted list of distinct `service` values across all valid lines.
   * Count services where `level.upper() == "ERROR"` using `collections.Counter`.
   * Return `{"unique_services": unique_services, "error_counts": dict(error_counter), "top_error_services": error_counter.most_common(top_k)}`.

2. **`RollingLatencyWindow(maxlen: int)`:**
   * Raise `ValueError` if `maxlen < 1`.
   * Store samples in `collections.deque[float](maxlen=maxlen)` (O(1) push/evict).
   * `record(ms: float) -> None`: raise `ValueError` if `ms < 0`, else append.
   * `average() -> float`: return `0.0` when empty, else `sum(samples) / len(samples)`.
   * `snapshot() -> list[float]`: return list in insertion order of currently retained items.
