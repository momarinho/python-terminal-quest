## Concept: Compiled Regexes & Named Capture Groups

Pre-compiling patterns once at module load with `re.compile(...)` avoids re-parsing the regex engine bytecode inside tight loops, and `(?P<name>...)` named groups turn positional `group(1)` guesses into self-documenting `.groupdict()` dicts.

### Compiled Patterns, `.fullmatch()` & `.finditer()`
```python
import re

CATALOG_RE = re.compile(
    r"^(?P<shelf>[A-Z]{2})-(?P<bin>\d{4}):\s*(?P<title>.+?)$"
)

match = CATALOG_RE.match("AB-0412: Field Guide")
if match:
    data = match.groupdict()  # {'shelf': 'AB', 'bin': '0412', 'title': 'Field Guide'}
```

### Guardrails, `.sub(callable)` & `.subn(callable)`
* Always use raw strings (`r"..."`) so backslashes (`\d`, `\s`, `\b`) aren't interpreted by Python string escaping.
* Anchor full-line parsers with `^...$` or `.fullmatch(...)` when validating entire tokens, and use `.finditer(...)` to extract all structured `key=value` tags across a line.
* Both `pattern.sub(repl_fn, text)` and `pattern.subn(repl_fn, text)` accept a **callable** receiving each `re.Match` object so replacements can preserve captured prefixes (`.subn` also returns `(new_text, match_count)`—ideal for audit counters in `04-07`):
```python
PHONE_RE = re.compile(r"\b(tel:)(\d{3})-(\d{4})\b", re.IGNORECASE)
masked = PHONE_RE.sub(lambda m: f"{m.group(1)}***-{m.group(3)}", "Tel:555-0199")
masked_text, hits = PHONE_RE.subn(lambda m: f"{m.group(1)}***-{m.group(3)}", "Tel:555-0199")
```

### Challenge
Implement `parse_access_entry` (returning `{"method": str, "path": str, "status": int, "latency_ms": int}` with `status` and `latency_ms` cast to `int`, or `None` on mismatch), `mask_bearer_tokens`, and `extract_trace_tags` in `regex_extractor.py`.
