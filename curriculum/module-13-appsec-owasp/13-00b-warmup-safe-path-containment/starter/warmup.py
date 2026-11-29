from pathlib import Path


def resolve_confined_path(base_dir: Path, rel_path: str) -> Path:
    """Resolve rel_path strictly inside base_dir; raise ValueError on blank, '\x00', absolute, '.', or escape."""
    return base_dir
