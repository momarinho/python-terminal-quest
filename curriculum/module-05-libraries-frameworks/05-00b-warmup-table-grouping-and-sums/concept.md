## Beginner Warm-Up 2: Row Grouping Before Pandas

Pandas DataFrames automate grouping and filtering tabular rows (in `05-02`, `df[df["col"] >= n]` and `df.groupby(...).agg(...)` replace manual `defaultdict` loops and comprehensions). Here is the plain-Python mental model using `collections.defaultdict(int)` and comprehensions:

```python
from collections import defaultdict

def sum_hits_by_route(events: list[dict[str, object]]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for ev in events:
        counts[str(ev["route"])] += int(ev["hits"])
    return dict(counts)

def filter_slow_requests(events: list[dict[str, int | str]], min_ms: int) -> list[dict[str, int | str]]:
    return [ev for ev in events if int(ev["ms"]) >= min_ms]
```

### Challenge
Open `warmup.py` and implement `sum_by_category(rows)` (summing `'amount'` per `'category'`) and `filter_min_amount(rows, min_amount)` (keeping rows with `'amount' >= min_amount`).
