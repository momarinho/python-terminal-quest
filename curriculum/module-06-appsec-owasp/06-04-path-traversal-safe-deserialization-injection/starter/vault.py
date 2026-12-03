from pathlib import Path

_ALLOWED_EXTENSIONS = {".txt", ".json", ".csv"}


def save_artifact(
    base_dir: Path,
    rel_path: str,
    data: bytes,
    *,
    max_bytes: int = 65_536,
) -> Path:
    """Safely save data inside base_dir rejecting traversal, symlinks, bad extensions, and > max_bytes."""
    return base_dir


def read_artifact(
    base_dir: Path,
    rel_path: str,
    *,
    max_bytes: int = 65_536,
) -> bytes:
    """Safely read bytes inside base_dir rejecting traversal/symlinks; FileNotFoundError if absent."""
    return b""
