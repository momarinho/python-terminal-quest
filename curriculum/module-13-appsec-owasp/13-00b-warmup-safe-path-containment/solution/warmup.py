from pathlib import Path


def resolve_confined_path(base_dir: Path, rel_path: str) -> Path:
    """Resolve rel_path strictly inside base_dir; raise ValueError on blank, '\x00', absolute, '.', or escape."""
    if not rel_path or not rel_path.strip() or "\x00" in rel_path:
        raise ValueError("Invalid relative path")
    raw = Path(rel_path)
    if raw.is_absolute():
        raise ValueError("Absolute paths are not allowed")
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / raw).resolve()
    if candidate == resolved_base or not candidate.is_relative_to(resolved_base):
        raise ValueError("Path escapes confined base directory")
    return candidate
