from pathlib import Path

_ALLOWED_SUFFIXES = {".txt", ".json"}


def _confine_tenant_file(base_dir: Path, tenant_id: str, name: str) -> Path:
    clean_tenant = tenant_id.strip()
    if not clean_tenant or "/" in clean_tenant or "\\" in clean_tenant or ".." in clean_tenant:
        raise ValueError("Invalid tenant_id")
    if not name or not name.strip() or "\x00" in name:
        raise ValueError("Invalid artifact name")
    rel = Path(name)
    if rel.is_absolute() or rel.suffix.lower() not in _ALLOWED_SUFFIXES:
        raise ValueError("Forbidden path or suffix")

    tenant_root = (base_dir / clean_tenant).resolve()
    probe = tenant_root
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ValueError("Symlinks are forbidden")
    resolved = (tenant_root / rel).resolve()
    if resolved == tenant_root or not resolved.is_relative_to(tenant_root):
        raise ValueError("Artifact path escapes tenant root")
    return resolved


def save_tenant_artifact(
    base_dir: Path,
    tenant_id: str,
    name: str,
    content: bytes,
    *,
    max_bytes: int = 32_768,
) -> Path:
    """Save content strictly inside (base_dir / tenant_id), enforcing suffix and symlink/traversal guards."""
    if len(content) > max_bytes:
        raise ValueError("Artifact exceeds max_bytes limit")
    target = _confine_tenant_file(base_dir, tenant_id, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


def read_tenant_artifact(
    base_dir: Path,
    tenant_id: str,
    name: str,
    *,
    max_bytes: int = 32_768,
) -> bytes:
    """Read artifact bytes from (base_dir / tenant_id); ValueError on unsafe path, FileNotFoundError if missing."""
    target = _confine_tenant_file(base_dir, tenant_id, name)
    if not target.is_file():
        raise FileNotFoundError(name)
    raw = target.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError("Artifact exceeds max_bytes limit")
    return raw
