## Beginner Warm-Up 1: Higher-Order Functions & `partial`

In Python, functions are first-class objects you can pass as arguments and pre-bind with `functools.partial`—the foundation for decorators and callbacks:

```python
from collections.abc import Callable
from functools import partial

def power(base: int, exp: int) -> int:
    return base ** exp

def run_twice(step: Callable[[int], int], start: int) -> int:
    return step(step(start))

def make_power_of(base: int) -> Callable[[int], int]:
    return partial(power, base)
```

### Challenge
Open `warmup.py` and complete `apply_twice(fn, value)` (returning `fn(fn(value))`) and `make_multiplier(factor)` (returning a 1-arg callable using `partial(multiply, factor)`).
