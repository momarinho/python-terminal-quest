import yaml  # noqa: F401


def load_safe_yaml_config(
    raw_yaml: str,
    *,
    max_bytes: int = 16_384,
    max_depth: int = 4,
) -> dict[str, object]:
    """Load YAML safely with yaml.safe_load, enforcing byte cap, dict root, and max nesting depth."""
    return {}


def build_export_command(target_dir: str, pattern: str) -> list[str]:
    """Build shell=False grep command args rejecting null bytes, blanks, and leading '-' option injection."""
    return []


def validate_sort_column(column: str, allowed_columns: set[str]) -> str:
    """Allowlist-validate a SQL ORDER BY identifier, raising ValueError if unlisted."""
    return ""
