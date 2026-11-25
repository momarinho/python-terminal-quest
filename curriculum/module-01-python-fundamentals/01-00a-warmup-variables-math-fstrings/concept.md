## Beginner Warm-Up 1: Variables, Math & `f-strings`

Welcome to Day 1! Every exercise starts with a worked example in a different domain so you can see the syntax and apply the pattern yourself.

### Reading a Python Function Signature
```python
def add_scores(x: int, y: int) -> int:
    return x + y
```
* `def` defines a reusable function, `(x: int, y: int)` are its input **parameters**, `-> int` documents the output type, and `return` sends the result back.

### Floor Division (`//`), Remainder (`%`), and `tuple[int, int]`
Use `//` for whole groups, `%` for the leftover, and `(a, b)` to pack two integers into a `tuple[int, int]`:
```python
def pack_boxes(total_items: int, box_size: int) -> tuple[int, int]:
    full_boxes = total_items // box_size
    leftover = total_items % box_size
    return (full_boxes, leftover)
```

### Formatting Text with `f"..."`
```python
def format_badge(hero: str, rank: int) -> str:
    return f"Hero {hero} reached Rank {rank}"
```

### Challenge
Open `warmup.py` and implement:
* `add_numbers(a, b)` -> integer sum `a + b`
* `split_bill_cents(total_cents, people)` -> `(each_share, leftover_cents)` using `//` and `%`
* `greet_player(name, level)` -> `"Welcome, <name>! Level <level>"`
