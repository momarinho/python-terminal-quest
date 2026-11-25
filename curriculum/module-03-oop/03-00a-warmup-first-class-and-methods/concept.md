## Beginner Warm-Up 1: Classes, `self` & Methods

A Python `class` bundles state (attributes on `self`) with behavior (methods receiving `self` as their first argument):

```python
class ScoreCounter:
    def __init__(self, points: int = 0) -> None:
        self.points = points

    def add_points(self, delta: int) -> None:
        self.points += delta

    def spend_points(self, cost: int) -> bool:
        if cost > self.points:
            return False
        self.points -= cost
        return True
```

### Challenge
Open `warmup.py` and complete `SimpleWallet.deposit(amount)` (add `amount` to `self.balance`) and `SimpleWallet.withdraw(amount)` (subtract `amount` and return `True` if affordable, or return `False` without modifying `self.balance` when `amount > self.balance`).
