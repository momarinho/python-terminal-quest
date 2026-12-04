from pathlib import Path

_ALLOWED_SUFFIXES = {".txt", ".json"}


def save_tenant_artifact(
    base_dir: Path,
    tenant_id: str,
    name: str,
    content: bytes,
    *,
    max_bytes: int = 32_768,
) -> Path:
    """Save content strictly inside (base_dir / tenant_id), enforcing max_bytes, {.txt, .json} suffixes, and symlink/traversal guards."""
    raise ValueError("Implement save_tenant_artifact")


def read_tenant_artifact(
    base_dir: Path,
    tenant_id: str,
    name: str,
    *,
    max_bytes: int = 32_768,
) -> bytes:
    """Read artifact bytes from (base_dir / tenant_id); ValueError on unsafe path, bad suffix, or > max_bytes; FileNotFoundError if missing."""
    raise FileNotFoundError(name)
