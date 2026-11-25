## Beginner Warm-Up 4: Loops, Default Args & `try / except`

Let's preview two tools you will master deeply in Module 1 (`01-04`, `01-05`, and `01-08`):

### 1. Accumulating Inside a `for` Loop Over `list[int]`
`numbers: list[int]` represents an ordered list of integers (`[1, 2, 3]`). Iterate over each item directly with `for item in items:`:
```python
def count_above_ten(values: list[int]) -> int:
    matches = 0
    for val in values:
        if val > 10:
            matches += 1
    return matches
```

### 2. Default Arguments & Catching `ValueError` with `try / except`
A parameter like `fallback: int = -1` supplies a default when omitted by the caller. Wrap risky conversions in `try:` and handle bad text in `except ValueError:`:
```python
def safe_parse_float(raw_text: str, fallback: float = 0.0) -> float:
    try:
        return float(raw_text.strip())
    except ValueError:
        return fallback
```

### Challenge
Open `warmup.py` and implement:
* `sum_positives(numbers)` -> sum of all numbers strictly greater than `0` (`0` if none)
* `parse_int_or_default(raw, default=0)` -> stripped `int(raw)` or `default` on `ValueError`
