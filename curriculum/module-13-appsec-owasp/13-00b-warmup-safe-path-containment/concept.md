## Beginner Warm-Up 2: Path Traversal Prevention

Joining strings or even writing `base / user_path` does **not** stop directory traversal: `Path("/srv/app") / "../../etc/passwd"` stays valid, and `"report.txt\x00.png"` crashes low-level C calls. Always canonicalize with `.resolve()` and verify `is_relative_to()`.

### Analogous Example: Confining HTML Template Lookups
```python
from pathlib import Path

def safe_template_path(template_root: Path, template_name: str) -> Path:
    if not template_name or "\x00" in template_name:
        raise ValueError("Invalid template name")
    raw = Path(template_name)
    if raw.is_absolute():
        raise ValueError("Absolute template paths are forbidden")
    root_resolved = template_root.resolve()
    full_path = (root_resolved / raw).resolve()
    if full_path == root_resolved or not full_path.is_relative_to(root_resolved):
        raise ValueError("Template escapes root directory")
    return full_path
```

### Required Contracts (`warmup.py`)
- `resolve_confined_path(base_dir: Path, rel_path: str) -> Path`:
  - Raise `ValueError` if `rel_path` is blank/whitespace, contains `"\x00"`, or is an absolute path (`Path(rel_path).is_absolute()`).
  - Resolve `base_dir` and `(resolved_base / rel_path)` using `.resolve()`.
  - Raise `ValueError` if the resolved target equals `resolved_base` itself (e.g., `"."`) or is not `is_relative_to(resolved_base)` (e.g., `"../secret.txt"`).
  - Return the resolved `Path`.
