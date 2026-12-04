import yaml


def _validate_yaml_events(raw_yaml: str, *, max_depth: int) -> None:
    """Validate YAML event stream before object expansion to block aliases and deep nesting."""
    depth = 0
    try:
        for event in yaml.parse(raw_yaml, Loader=yaml.SafeLoader):
            if isinstance(event, yaml.AliasEvent):
                raise ValueError("YAML aliases are forbidden")
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                if depth > max_depth:
                    raise ValueError(f"YAML nesting depth exceeds max_depth={max_depth}")
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML syntax: {exc}") from exc


def load_safe_yaml_config(
    raw_yaml: str,
    *,
    max_bytes: int = 16_384,
    max_depth: int = 4,
) -> dict[str, object]:
    """Load YAML safely with yaml.safe_load, blocking aliases and deep nesting before expansion."""
    if len(raw_yaml.encode("utf-8")) > max_bytes:
        raise ValueError("YAML payload exceeds max_bytes")
    _validate_yaml_events(raw_yaml, max_depth=max_depth)
    try:
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML syntax: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Top-level YAML document must be a mapping (dict)")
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
