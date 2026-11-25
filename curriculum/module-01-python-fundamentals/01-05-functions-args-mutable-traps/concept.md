## Concept: Python Function Parameters & The Mutable Default Trap

In Python, default parameter values are evaluated **once at function definition time (`def`)**, not on every call!

### The Classic Bug
```python
# BUG: every call without `labels` shares and mutates the SAME list!
def tag_artifact(name: str, labels: list[str] = []) -> list[str]:
    labels.append(name)
    return labels
```

**Fix:** Default to `None` and create a fresh list inside the body (copying caller lists with `list(labels)` so caller inputs are never mutated either):
```python
def tag_artifact(name: str, labels: list[str] | None = None) -> list[str]:
    result = list(labels) if labels is not None else []
    result.append(name)
    return result
```

### `*args`, Keyword-Only Parameters, and `**kwargs`
* `*args` collects extra positional arguments into a `tuple` (convert to `list(args)` if callers expect a JSON-style `list`).
* Any parameter placed after `*args` (or after a bare `*`) is **keyword-only** (`severity="info"`), preventing accidental positional swaps.
* `**kwargs` collects extra keyword arguments into a `dict` (`dict(kwargs)` returns a standard `dict`).

```python
def make_log_record(source: str, *tags: str, level: str = "info", **meta: str) -> dict[str, object]:
    return {"source": source, "tags": list(tags), "level": level, "meta": dict(meta)}
```

### Challenge
In `audit_tags.py` (where the `build_metric_event` signature is already defined):
1. Fix the mutable default bug in `append_audit_tag` (`tags: list[str] | None = None`) without mutating any caller-supplied list.
2. Implement `build_metric_event` returning `{"metric": metric, "labels": list(labels), "severity": severity, "attrs": dict(attrs)}`.
