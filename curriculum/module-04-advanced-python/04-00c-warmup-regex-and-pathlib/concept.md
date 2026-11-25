## Beginner Warm-Up 3: `re.search` & `pathlib.Path`

Modern Python combines `re.search(...)` for pattern extraction and `pathlib.Path` for clean cross-platform file I/O:

```python
import re
from pathlib import Path

def extract_year_tag(text: str) -> str | None:
    found = re.search(r"YEAR-\d{4}", text)
    return found.group(0) if found else None

def write_utf8_log(dest: Path, body: str) -> None:
    dest.write_text(body, encoding="utf-8")
```

### Challenge
Open `warmup.py` and implement:
* `extract_ticket_id(text)` -> first `'TKT-<digits>'` substring or `None`
* `save_text_file(target, content)` -> write UTF-8 text to `target` `Path`
