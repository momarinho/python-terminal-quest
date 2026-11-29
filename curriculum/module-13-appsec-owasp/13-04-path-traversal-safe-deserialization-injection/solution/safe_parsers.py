import yaml


def _nesting_depth(value: object) -> int:
    if isinstance(value, dict):
        if not value:
            return 1
        return 1 + max(_nesting_depth(v) for v in value.values())
    if isinstance(value, list):
        if not value:
            return 1
        return 1 + max(_nesting_depth(item) for item in value)
    return 0


def load_safe_yaml_config(
    raw_yaml: str,
    *,
    max_bytes: int = 16_384,
    max_depth: int = 4,
) -> dict[str, object]:
    """Load YAML safely with yaml.safe_load, enforcing byte cap, dict root, and max nesting depth."""
    if len(raw_yaml.encode("utf-8")) > max_bytes:
        raise ValueError("YAML payload exceeds max_bytes")
    try:
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML syntax: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Top-level YAML document must be a mapping (dict)")
    if _nesting_depth(parsed) > max_depth:
        raise ValueError(f"YAML nesting depth exceeds max_depth={max_depth}")
    return dict(parsed)


def build_export_command(target_dir: str, pattern: str) -> list[str]:
    """Build shell=False grep command args rejecting null bytes, blanks, and leading '-' option injection."""
    clean_dir = target_dir.strip()
    clean_pat = pattern.strip()
    if not clean_dir or not clean_pat or "\x00" in target_dir or "\x00" in pattern:
        raise ValueError("Invalid command argument")
    if clean_pat.startswith("-"):
        raise ValueError("Pattern must not begin with '-' (option injection)")
    return ["grep", "-rn", "--", clean_pat, clean_dir]


def validate_sort_column(column: str, allowed_columns: set[str]) -> str:
    """Allowlist-validate a SQL ORDER BY identifier, raising ValueError if unlisted."""
    cleaned = column.strip()
    if cleaned not in allowed_columns:
        raise ValueError(f"Disallowed sort column: {column!r}")
    return cleaned
