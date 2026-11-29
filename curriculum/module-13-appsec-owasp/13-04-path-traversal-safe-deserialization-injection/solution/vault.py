from pathlib import Path

_ALLOWED_EXTENSIONS = {".txt", ".json", ".csv"}


def _confine_artifact_path(base_dir: Path, rel_path: str) -> Path:
    if not rel_path or not rel_path.strip() or "\x00" in rel_path:
        raise ValueError("Invalid relative artifact path")
    rel = Path(rel_path)
    if rel.is_absolute():
        raise ValueError("Absolute paths are forbidden")
    if rel.suffix.lower() not in _ALLOWED_EXTENSIONS:
        raise ValueError(f"Disallowed file extension: {rel.suffix!r}")

    resolved_base = base_dir.resolve()
    probe = resolved_base
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ValueError("Symlinks are forbidden inside artifact vault")

    resolved_target = (resolved_base / rel).resolve()
    if resolved_target == resolved_base or not resolved_target.is_relative_to(resolved_base):
        raise ValueError("Path escapes base_dir")
    return resolved_target


def save_artifact(
    base_dir: Path,
    rel_path: str,
    data: bytes,
    *,
    max_bytes: int = 65_536,
) -> Path:
    """Safely save data inside base_dir rejecting traversal, symlinks, bad extensions, and > max_bytes."""
    if len(data) > max_bytes:
        raise ValueError(f"Artifact exceeds max_bytes limit ({len(data)} > {max_bytes})")
    target = _confine_artifact_path(base_dir, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def read_artifact(
    base_dir: Path,
    rel_path: str,
    *,
    max_bytes: int = 65_536,
) -> bytes:
    """Safely read bytes inside base_dir rejecting traversal/symlinks; FileNotFoundError if absent."""
    target = _confine_artifact_path(base_dir, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"Artifact not found: {rel_path}")
    raw = target.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError(f"Artifact exceeds max_bytes limit ({len(raw)} > {max_bytes})")
    return raw
