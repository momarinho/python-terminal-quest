## Beginner Warm-Up 2: `@property` & Inheritance

`@property` exposes a computed method as a read-only attribute (`circle.diameter`), while subclasses inherit parent attributes and override methods cleanly:

```python
class Circle:
    def __init__(self, radius: int) -> None:
        self.radius = radius

    @property
    def diameter(self) -> int:
        return self.radius * 2

class Account:
    def __init__(self, handle: str) -> None:
        self.handle = handle

    def tag(self) -> str:
        return self.handle

class StaffAccount(Account):
    def tag(self) -> str:
        return f"[STAFF] {self.handle}"
```

### Challenge
Open `warmup.py` and complete `Rectangle.area` (computing `width * height` as a `@property`) and `AdminBadge.label()` (returning `"[ADMIN] <name>"`).
