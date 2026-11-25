## Concept: Classes & `@dataclass` Domain Modeling

Python's `@dataclass` decorator auto-generates `__init__`, `__repr__`, and `__eq__` from type-annotated class fields—eliminating repetitive constructor boilerplate while keeping invariants explicit.

### Frozen Records, `__post_init__`, and `default_factory`
* `@dataclass(frozen=True)` makes instances immutable (and hashable when all fields are hashable), ideal for value objects.
* `__post_init__(self)` runs right after `__init__` to validate invariants or normalize fields. Because `frozen=True` blocks normal `self.name = ...` assignment inside `__post_init__`, update normalized fields using `object.__setattr__(self, "name", cleaned)`.
* Never write `items: list[str] = []` on a dataclass (Python rejects mutable defaults with `ValueError`)! Use `field(default_factory=list)` instead.
* Note: the starter file pre-scaffolds `@dataclass(frozen=True)` on `ServiceEndpoint` and `field(default_factory=list)` on `ClusterSnapshot` so you can focus on `__post_init__` normalization/validation and methods.

```python
from dataclasses import dataclass, field

@dataclass(frozen=True)
class LibraryBook:
    isbn: str
    title: str
    pages: int

    def __post_init__(self) -> None:
        cleaned = self.isbn.strip()
        if not cleaned or self.pages <= 0:
            raise ValueError("Book requires non-empty ISBN and positive pages")
        object.__setattr__(self, "isbn", cleaned)

@dataclass
class ReadingShelf:
    name: str
    books: list[LibraryBook] = field(default_factory=list)
```

### Challenge
Complete `ServiceEndpoint.__post_init__` (trim `name` via `object.__setattr__`, reject blank `name`, validate `1 <= port <= 65535` and `latency_ms >= 0`) and `ClusterSnapshot` (`register()` and `healthy_ratio()`, returning `0.0` when empty) in `cluster_models.py`.
