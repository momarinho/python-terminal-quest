## Beginner Warm-Up 2: Strings & Type Conversion

In Python scripts, environment flags and user inputs arrive as raw text (`str`). Here are the 3 everyday tools to normalize and convert them safely—before `01-01` tackles multi-field configuration parsing and truthiness traps:

### 1. `.strip().lower()` for Clean Text
```python
def normalize_username(raw_name: str) -> str:
    return raw_name.strip().lower()
```

### 2. Casting Text to Whole Numbers (`int(...)`)
Strip outer whitespace before passing text into `int(...)`:
```python
def parse_age(raw_age: str) -> int:
    return int(raw_age.strip())
```

### 3. Safe Boolean Text Check (`in {"true", "1", "yes"}`)
Remember: `bool("false")` is `True` because any non-empty string is truthy! Instead, normalize the text and check membership against an allowed set `{...}` with `in`:
```python
def is_yes_flag(text: str) -> bool:
    return text.strip().lower() in {"y", "yes", "ok"}
```

### Challenge
Open `warmup.py` and implement:
* `clean_label(raw)` -> strip outer spaces and lowercase
* `parse_count(raw)` -> strip spaces and convert to `int`
* `is_enabled(raw)` -> `True` if cleaned text is `'true'`, `'1'`, or `'yes'`, else `False`
