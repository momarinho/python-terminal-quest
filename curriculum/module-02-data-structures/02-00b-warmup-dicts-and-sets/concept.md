## Beginner Warm-Up 2: Dictionaries & Sets

`dict` provides `O(1)` key-value lookups without `KeyError` when using `.get()`, while `set` automatically deduplicates elements:

```python
def get_stock_count(inventory: dict[str, int], sku: str) -> int:
    return inventory.get(sku, 0)

def unique_hosts(hosts: list[str]) -> list[str]:
    return sorted(set(hosts))
```

* Calling `sorted(...)` on a `set` returns a sorted `list` in ascending alphabetical order.

### Challenge
Open `warmup.py` and complete:
* `safe_lookup(scores, player)` -> player's score, or `0` if `player` is absent
* `unique_sorted_tags(tags)` -> sorted list of unique tag strings
