## Beginner Warm-Up 3: `@dataclass(frozen=True)`

`@dataclass` auto-generates `__init__`, `__repr__`, and `==` from annotated class fields. Adding `frozen=True` makes instances immutable (raising `FrozenInstanceError` on attribute reassignment):

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class QuestItem:
    title: str
    reward_xp: int = 50

def describe_item(item: QuestItem) -> str:
    return f"{item.title} [{item.reward_xp} XP]"
```

### Challenge
Open `warmup.py`:
1. Fix `Badge.points` default value to `10`.
2. Implement `format_badge(badge)` returning `'<name> (+<points> XP)'`.
3. Implement `add_tag(tags=None)` returning a **new** list containing existing `tags` (if given) plus `'verified'` without a mutable default trap.
