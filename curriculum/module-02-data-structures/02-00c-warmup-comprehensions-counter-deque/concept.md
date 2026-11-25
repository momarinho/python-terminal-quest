## Beginner Warm-Up 3: Comprehensions, `Counter` & `deque`

Three standard-library idioms that replace verbose manual loops:

```python
from collections import Counter, deque

def square_evens(values: list[int]) -> list[int]:
    return [v * v for v in values if v % 2 == 0]

def top_status_code(codes: list[str]) -> str:
    # most_common(1) returns [(item, count)]; [0][0] unpacks the top item
    return Counter(codes).most_common(1)[0][0]

def recent_logs(lines: list[str], cap: int) -> list[str]:
    return list(deque(lines, maxlen=cap))
```

* `deque(iterable, maxlen=N)` keeps only the final `N` items in `O(1)` eviction time.

### Challenge
Open `warmup.py` and implement `double_positives(nums)`, `most_common_word(words)`, and `keep_recent(events, limit)`.
