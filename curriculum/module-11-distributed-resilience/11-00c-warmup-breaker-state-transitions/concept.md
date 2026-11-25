## Beginner Warm-Up 3: Circuit Breaker State Basics

A circuit breaker stops hammering a failing dependency once consecutive failures reach `threshold`, and resets cleanly when a call succeeds:

```python
class ErrorGate:
    def __init__(self, limit: int = 3) -> None:
        self.limit = limit
        self.errors = 0
        self.status = "CLOSED"

    def on_error(self) -> None:
        self.errors += 1
        if self.errors >= self.limit:
            self.status = "OPEN"

    def on_ok(self) -> None:
        self.errors = 0
        self.status = "CLOSED"
```

### Challenge
Open `warmup.py` and complete `SimpleBreaker.record_failure()` (increment `self.failures` and trip `self.state` to `"OPEN"` at `self.threshold`) and `SimpleBreaker.record_success()` (reset `self.failures` to `0` and `self.state` to `"CLOSED"`).
