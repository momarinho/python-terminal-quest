## Beginner Warm-Up 2: Lazy `yield` Generators

Instead of materializing a full `list` in memory, `yield` produces items one at a time on demand (`yield from` delegates an entire iterable):

```python
from collections.abc import Iterator

def iter_multiples_of_five(stop: int) -> Iterator[int]:
    yield from range(0, stop + 1, 5)

def iter_uppercase_words(words: list[str]) -> Iterator[str]:
    for word in words:
        cleaned = word.strip()
        if cleaned:
            yield cleaned.upper()
```

### Challenge
Open `warmup.py` (replacing the `if False: yield ...` placeholder stubs) and implement `iter_evens(limit)` (even ints `0..limit` inclusive) and `iter_non_empty(lines)` (stripped non-blank lines).
