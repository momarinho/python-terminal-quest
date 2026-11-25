## Beginner Warm-Up 1: List Indexing & Slicing

Python lists are zero-indexed, support negative indexes from the end (`seq[-1]`), and slice cleanly with `[start:stop]` without mutating the original list:

```python
def head_and_tail(entries: list[str]) -> tuple[str, str]:
    return (entries[0], entries[-1])

def first_two(scores: list[int]) -> list[int]:
    return scores[:2]
```

* Negative start slices like `seq[-n:]` grab up to the last `n` elements safely—even when `len(seq) < n`!

### Challenge
Open `warmup.py` and implement:
* `first_and_last(items)` -> `(first_item, last_item)` from a non-empty list
* `last_three(items)` -> up to the last 3 items without modifying `items`
