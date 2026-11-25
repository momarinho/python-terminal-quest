## Concept: Declarative Built-ins (`any`, `all`, `sorted`, `min`/`max` with `key`)

Python's built-in functions replace verbose loops with concise, short-circuiting expressions. This lesson also previews four building blocks you'll explore in depth in Modules 2 and 4: **safe dict lookups**, **generator expressions**, **list comprehensions**, and **`lambda` sort keys**.

### 1. Short-Circuit Predicates & Generator Expressions
* `all(expr for x in items)` stops at the first `False` (note: `all([])` is `True`, so guard `bool(items)` first!).
* `any(expr for x in items)` stops at the first `True`.
* Use `item.get("key", default)` on dictionaries to safely read a value without crashing on missing keys.

### 2. List Comprehensions & `lambda` Key Ranking (`sorted`, `min`, `max`)
* `[x for x in items if condition]` builds a filtered list in one line.
* `sorted(items, key=...)` returns a **new** list (never mutates `items` like `.sort()`).
* An inline `lambda c: ...` defines a tiny 1-line key function; returning a tuple breaks ties deterministically, and negating numbers (`-score`) mixes descending primary with ascending tie-breaking:

```python
def top_audition(candidates: list[dict[str, object]]) -> str:
    eligible = [c for c in candidates if bool(c.get("active", True))]
    winner = max(
        eligible,
        key=lambda c: (int(c["score"]), -int(c["mistakes"]), str(c["name"])),
    )
    return str(winner["name"])
```

### Challenge & Input Schemas (`deploy_gates.py`)
1. **`is_release_ready(checks)`**: each dict has `{"name": str, "passed": bool}`. Return `True` iff `checks` is non-empty and every check has `passed=True`.
2. **`has_blocking_alert(alerts)`**: each dict has `{"severity": str, "acked": bool}`. Return `True` if any alert has `severity == "critical"` and `acked == False`.
3. **`rank_endpoints(endpoints)`**: each dict has `{"path": str, "error_rate": float, "p99_ms": int}`. Return `path` strings ordered by `error_rate` **desc**, then `p99_ms` **desc**, then `path` **asc** (without mutating `endpoints`).
4. **`fastest_healthy_region(regions)`**: each dict has `{"name": str, "healthy": bool, "latency_ms": int}`. Filter `healthy == True` regions; **raise `ValueError`** if none are healthy; otherwise return the `name` with lowest `latency_ms` (tie-break `name` **asc**).
