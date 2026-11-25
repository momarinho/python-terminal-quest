## Beginner Warm-Up 1: Scaling & Mean Foundations

Before swapping Python loops for vectorized NumPy C-arrays in `05-01`, warm up on element-wise scaling and empty-safe averages (in `05-01`, `np.asarray(...)` + boolean masks like `arr[arr >= 0]` replace list comprehensions in a single C pass):

```python
from statistics import mean

def apply_offset(readings: list[float], offset: float) -> list[float]:
    return [r + offset for r in readings]

def safe_mean(readings: list[float]) -> float:
    return mean(readings) if readings else 0.0
```

### Challenge
Open `warmup.py` and complete:
* `scale_values(values, factor)` -> new list with every element multiplied by `factor`
* `average_or_zero(values)` -> arithmetic mean of `values`, or `0.0` when `values` is empty
