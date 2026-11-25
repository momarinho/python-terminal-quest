## Concept: Clean String Parsing Without Regex Fragility

Python's built-in `str` methods solve most log and protocol parsing cleanly without brittle regular expressions.

### Essential Parsing Tools
* `text.removeprefix("Bearer ")` / `text.removesuffix(".log")` — safer than `.lstrip(...)` / `.rstrip(...)`, which strip *character sets* rather than exact prefixes/suffixes!
* `text.split(None, 1)` (`maxsplit=1` on arbitrary whitespace) — separates the scheme and token cleanly even with extra internal spaces like `"  bearer   earring_token "`, then check `scheme.lower() == "bearer"` and a non-empty stripped token (raising `ValueError` otherwise).
* `token.split("=", 1)` (`maxsplit=1`) — splits only on the **first** `=`, preserving any `=` inside base64 tokens or URLs. In `parse_kv_log`, raise `ValueError` if any token lacks `"="` or has an empty key after trimming.
* `key.casefold()` — stronger Unicode-aware case normalization than `.lower()`.
* `" ".join(parts)` — builds strings in `O(N)` instead of repeated `+=` concatenation.

```python
def parse_parcel_label(raw: str) -> tuple[str, str]:
    cleaned = raw.strip().removeprefix("PARCEL:")
    code, route = cleaned.split("|", 1)
    return code.strip().upper(), route.strip()
```

### Challenge
Implement `extract_bearer_token`, `parse_kv_log`, and `format_kv_line` in `kv_log_parser.py`.
