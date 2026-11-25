## Concept: Tuples, Starred Unpacking & `set` Algebra

Tuples represent fixed-structure immutable records, while sets provide hash-backed `O(1)` membership checks and set operations (`|`, `&`, `-`, `^`).

### Starred Tuple Unpacking
```python
plant_id, genus, *tags = ("BOT-19", "Quercus", "oak", "deciduous", "native")
```
If you receive a variable-length tuple, starred unpacking (`first, *middle, last`) extracts head/tail fields cleanly.

### Order-Preserving Deduplication in `O(N)`
Converting a list to `set(items)` destroys insertion order, while checking `if x not in result_list` is `O(N²)`. Combine a `seen` set for `O(1)` membership tests with a `result` list to keep first-seen order:
```python
seen: set[str] = set()
ordered_tags: list[str] = []
for tag in raw_tags:
    if tag not in seen:
        seen.add(tag)
        ordered_tags.append(tag)
```
Inside your own function, initialize an empty `seen: set[str]`, append items to your output list only on their first occurrence, and return that list.

### Challenge
Implement `split_route_record`, `audit_permission_drift`, and `dedupe_preserve_order` in `rbac_audit.py`.
