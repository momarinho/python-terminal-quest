## Beginner Warm-Up 3: Dependency Injection for Clean Tests

Pass a `typing.Protocol` dependency into business functions so unit tests can inject a lightweight in-memory fake instead of hitting external APIs:

```python
from typing import Protocol

class AuditLogger(Protocol):
    def record(self, actor: str, action: str) -> None: ...

class InMemoryAuditLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, str]] = []

    def record(self, actor: str, action: str) -> None:
        self.entries.append((actor, action))

def publish_release(actor: str, logger: AuditLogger) -> str:
    logger.record(actor, "RELEASE")
    return f"released:{actor}"
```

### Challenge
Open `warmup.py` and implement `MemoryNotifier.send(recipient, msg)` (recording `(recipient, msg)` in `self.sent`) and `welcome_user(email, notifier)` (calling `notifier.send(email, "Welcome!")` and returning `f"welcomed:{email}"`).
