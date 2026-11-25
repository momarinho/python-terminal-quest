## Beginner Warm-Up 3: `if / elif / else` & Explicit `None`

Two essential Python decision rules every backend developer relies on daily:

### 1. Chained `if / elif / else`
Order branches from strictest to broadest so the first matching condition wins:
```python
def grade_score(points: int) -> str:
    if points >= 90:
        return "A"
    elif points >= 70:
        return "B"
    else:
        return "C"
```

### 2. Optional Types (`int | None`) & Why `if val:` Breaks on `0`
`int | None` means a value can be **either** an integer **or** `None` (absent). Because `0` is **falsy** in Python, `val or 5` would wrongly overwrite `0` with `5`! Always check **`is None`** explicitly:
```python
def normalize_timeout(seconds: int | None) -> int:
    if seconds is None:
        return 10
    return seconds
```

### Challenge
Open `warmup.py` and implement:
* `classify_temp(celsius)` -> `'HOT'` (`>= 30`), `'WARM'` (`15..29`), or `'COLD'` (`< 15`)
* `normalize_retries(retries)` -> `3` only when `retries is None`; preserve `0` as `0`
