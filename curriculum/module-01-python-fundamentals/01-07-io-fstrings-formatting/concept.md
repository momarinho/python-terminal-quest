## Concept: Structured Formatting (`f-strings`) & Stream I/O

Python f-strings (`f"{expr:spec}"`) combine readability with full mini-language formatting for alignment, padding, thousands separators, and percentages.

### Format Specifier Mini-Language
* `{label:<14}` — left-align inside a 14-character column
* `{count:>6,}` — right-align with comma thousands separators
* `{ratio:6.2%}` — multiply by 100 and format with 2 decimals + `%`
* `{temp:+06.1f}` — signed float padded with leading zeros

```python
def format_weather_row(station: str, readings: int, humidity_ratio: float) -> str:
    return f"{station:<12} | {readings:>6,} | {humidity_ratio:6.1%}"
```

### Testable `sys.stdin` / `sys.stdout` Functions
Hardcoding `input()` or `print()` makes CLI processors awkward to test. Accept optional `stdin_stream: TextIO | None = None` / `stdout_stream: TextIO | None = None` defaulting to `sys.stdin` / `sys.stdout`! Iterate non-empty stripped lines (`for raw_line in in_s:`), split `"a,b,c"` via `line.split(",", maxsplit=2)`, and emit lines with `out_s.write(f"{row}\n")`.

### Challenge & Validation Rules (`slo_report.py`)
1. **`format_slo_row(service, requests, errors)`**:
   * **Validation:** Raise **`ValueError`** if `requests < 0`, `errors < 0`, or `errors > requests`.
   * **Zero-traffic edge case:** When `requests == 0` (and `errors == 0`), `success_rate` is `1.0` (`100.00%`); otherwise `(requests - errors) / requests`.
   * Return `f"{service:<16} | {requests:>7,} | {errors:>5,} | {success_rate:6.2%}"`.
2. **`emit_slo_report(stdin_stream=None, stdout_stream=None)`**:
   * Skip blank lines, parse `'service,requests,errors'`, format each row via `format_slo_row`, write `row + "\n"` to `out_s`, and return the integer count of emitted rows.
