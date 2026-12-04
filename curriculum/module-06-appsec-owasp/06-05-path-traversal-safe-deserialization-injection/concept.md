## Concept: File Vaults, Safe Deserialization & Injection Boundaries

Three recurring Python security bugs share one root cause—**mixing untrusted user data with structural interpretation**:
1. **Path Traversal & Symlink Escapes (`vault.py`):** Even if `"link.txt"` looks safe lexically, a symlink pointing to `/etc/passwd` escapes `base_dir` unless you check `.is_symlink()` and `.resolve().is_relative_to(base_dir.resolve())`!
2. **Unsafe Deserialization (`safe_parsers.py`):** Calling `pickle.loads` or PyYAML's `yaml.load` executes arbitrary Python constructors (`!!python/object/apply:...`). Always use `yaml.safe_load`, **and** guard against billion-laughs alias bombs and deep nesting **before** `yaml.safe_load` expands the object graph in memory (via `yaml.parse` event validation or a `SafeLoader` subclass).
3. **CLI Option & SQL `ORDER BY` Injection:** Even with `subprocess.run(argv, shell=False)`, a user pattern like `"-e"` or `"--exec=..."` acts as a flag unless you reject leading `-` or separate options with `"--"`. And SQL bind parameters cannot bind column names in `ORDER BY`—only an explicit allowlist works.

### Exact Specifications
1. **`vault.py` (`_ALLOWED_EXTENSIONS = {".txt", ".json", ".csv"}`):**
   - `save_artifact(base_dir: Path, rel_path: str, data: bytes, *, max_bytes: int = 65_536) -> Path`:
     - Reject blank `rel_path`, `"\x00"`, absolute paths, disallowed suffixes (`not in {".txt", ".json", ".csv"}`), or `len(data) > max_bytes` with `ValueError`.
     - Reject any symlink along the target path inside `base_dir`, require `resolved_target != resolved_base` and `resolved_target.is_relative_to(resolved_base)` (else `ValueError`). Create parent directories, write `data`, return `resolved_target`.
   - `read_artifact(base_dir: Path, rel_path: str, *, max_bytes: int = 65_536) -> bytes`:
     - Enforce the same confinement/extension/symlink rules (`ValueError`), raise `FileNotFoundError` if missing/not a file, raise `ValueError` if file exceeds `max_bytes`, return bytes.
2. **`safe_parsers.py`:**
   - `load_safe_yaml_config(raw_yaml: str, *, max_bytes: int = 16_384, max_depth: int = 4) -> dict[str, object]`: reject UTF-8 byte length `> max_bytes`; validate before object expansion (via `yaml.parse` events or a custom `SafeLoader`) to reject YAML aliases (`AliasEvent`) and container nesting depth `> max_depth` (counting top-level dict as depth `1`; raise `ValueError`); parse strictly with `yaml.safe_load` (raising `ValueError` on `YAMLError`); and require a top-level `dict`.
   - `build_export_command(target_dir: str, pattern: str) -> list[str]`: reject blank strings, `"\x00"`, or `pattern.startswith("-")` (option injection) with `ValueError`; return `["grep", "-rn", "--", pattern, target_dir]`.
   - `validate_sort_column(column: str, allowed_columns: set[str]) -> str`: return stripped column if in `allowed_columns`; otherwise raise `ValueError`.
