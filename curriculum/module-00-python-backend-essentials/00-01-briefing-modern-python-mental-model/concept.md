## Briefing: Modern Python 3.13 & Production Backend Mental Model

If you already know TypeScript, Java, Go, or Rust, you do not need slow syntax hand-holding—you need the **exact places Python diverges from other languages** and the **production backend invariants** (typing, streaming I/O, Pydantic boundaries, asyncio, SQLAlchemy 2.0, FastAPI, and graceful shutdown) that keep services reliable under load.

### 4 Non-Negotiable Python 3.13 Habits

1. **Money & Precision (`Decimal` from `str`, never `float`):**
   * `0.1 + 0.2 == 0.30000000000000004` in IEEE-754 binary `float`. Construct `Decimal("0.10")` from **strings** (not `Decimal(0.1)`) and quantize explicitly with `ROUND_HALF_UP`.

2. **Names Are References & Defaults Run Once:**
   * `def add_item(items: list[str] = [])` creates **one shared list** at module import time. Always default to `None` (`items: list[str] | None = None`) and initialize inside the function body (`target = list(items) if items is not None else []`).
   * On dataclasses, use `field(default_factory=list)` or immutable `tuple[str, ...] = ()` rather than mutable defaults.

3. **Modern Typing & Structural Matching (`|`, PEP 695, `match/case`):**
   * Prefer `int | None` over legacy `Optional[int]`, and built-in generics (`list[str]`, `dict[str, int]`) over `typing.List`/`typing.Dict`.
   * Use **PEP 695** type-parameter syntax (Python 3.12+) instead of verbose `TypeVar(...)` declarations:
     ```python
     type MoneyMap[K] = dict[K, Decimal]

     def first_or_none[T](items: list[T]) -> T | None:
         return items[0] if items else None
     ```
   * Remember `isinstance(True, int)` is `True` in Python because `bool` subclasses `int`—always guard `not isinstance(val, bool)` when matching `int(val)` patterns in `match/case`.

4. **`uv` + `ruff` Toolchain Discipline:**
   * `uv` manages isolated `.venv`s and deterministic lockfiles (`uv.lock`), while `ruff` catches `B006` mutable defaults, `F401` dead imports, and `B904` unchained re-raises (`raise DomainError(...) from exc`) in milliseconds.
