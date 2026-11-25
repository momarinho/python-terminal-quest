## Concept: Idiomatic Python Loops (`enumerate`, `zip`, `while`)

Python `for` loops iterate directly over items rather than manual index counters (`for i in range(len(items))`).

### `enumerate`, `zip(..., strict=True)` & Building Lists
* Use `enumerate(items, start=1)` when you need both a 1-based index and the element.
* Use `zip(seq_a, seq_b, strict=True)` when two sequences must have identical lengths; `strict=True` raises `ValueError` instead of silently truncating mismatched inputs!
* Start with `result: list[str] = []` and call `result.append(...)` inside the loop (`len(result)` checks how many items have been added).

```python
def label_book_batches(titles: list[str], page_counts: list[int]) -> list[str]:
    result: list[str] = []
    for batch_num, (title, pages) in enumerate(zip(titles, page_counts, strict=True), start=1):
        result.append(f"Batch #{batch_num}: {title} ({pages}p)")
    return result
```

### Bounded `while` Loops
Whenever a `while` loop retries work or drains a budget, enforce **both** the attempt cap (`len(delays) < max_attempts`) and remaining budget (`delay <= remaining`), returning `[]` immediately if `initial_delay_ms <= 0`, `max_attempts <= 0`, or `budget_ms <= 0`.

### Challenge
Implement the 3 functions in `canary_loops.py`:
* `pair_node_latencies(nodes, latencies_ms)`: return strings formatted as `'<node>:<latency>ms'` (e.g., `'n1:12ms'`), raising `ValueError` via `zip(..., strict=True)` on length mismatch.
* `first_degraded_stage(error_rates, threshold)`: return the 1-based index of the first stage strictly above `threshold` (`rate > threshold`), else `None`.
* `simulate_backoff_attempts(initial_delay_ms, max_attempts, budget_ms)`: start at `delay = initial_delay_ms`, `remaining = budget_ms`, double `delay` each step, and append each delay while `len(delays) < max_attempts` and the **cumulative sum** fits within `budget_ms` (`delay <= remaining`).
