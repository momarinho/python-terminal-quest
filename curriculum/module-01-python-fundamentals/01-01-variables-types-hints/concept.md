## Concept: Dynamic Variables, Explicit Casting & Type Hints

Python variables bind names to strongly typed objects at runtime—you never get silent string-to-number coercion like `"5" + 2` (which raises `TypeError`). Modern Python 3.13 pairs runtime type safety with readable static type hints (`int`, `float`, `bool`, `str`, and `X | None` union syntax).

### Provided Starter Context (No Prior Knowledge Needed Yet)
In `config_parser.py`, the `dict[str, int | float | bool | str | None]` return dictionary, the `_TRUTHY = {"1", "true", "yes", "on"}` set of truthy strings, and the `raw_region` `None` normalization line are **already scaffolded for you** (you will master `dict`, `set`, and union hints in Module 2). Focus on the three explicit conversions inside the function body.

### Explicit Type Conversion & Truthiness Traps
When reading configuration from environment variables or CLI flags, every raw input begins as a `str`. Convert explicitly—and watch out for `bool("false")` and optional `None` values:

```python
def parse_greenhouse_sensor(
    raw_zone: str,
    raw_target_temp: str,
    raw_misting: str,
    raw_note: str | None = None,
) -> dict[str, int | float | bool | str | None]:
    zone = int(raw_zone.strip())
    target_temp = float(raw_target_temp.strip())
    misting = raw_misting.strip().lower() in {"1", "true", "yes", "on"}
    note = (raw_note.strip() or None) if raw_note is not None else None
    return {
        "zone": zone,
        "target_temp": target_temp,
        "misting": misting,
        "note": note,
    }
```

### Why `bool("false")` Is a Classic Trap
In Python, `bool(value)` tests **truthiness**, not string spelling:
* `bool("false")` and `bool("0")` both evaluate to `True` because any non-empty string is truthy!
* Always normalize booleans explicitly (`raw.strip().lower() in _TRUTHY`) and check numeric/port bounds cleanly.
* Blank optional strings (`"   "`) strip down to `""`, which `(s.strip() or None)` collapses cleanly into `None`.

### Challenge
Complete `parse_service_config` in `config_parser.py` by replacing the placeholder values for `port`, `timeout_sec`, and `tls_enabled`:
1. Cast `raw_port.strip()` to an `int`.
2. Cast `raw_timeout.strip()` to a `float`.
3. Parse `raw_tls` safely into a `bool` (`True` when `raw_tls.strip().lower()` is in `_TRUTHY`, and `False` otherwise—never `bool(raw_tls)`!).
