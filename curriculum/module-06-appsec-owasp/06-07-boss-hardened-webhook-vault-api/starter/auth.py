import hashlib  # noqa: F401
import hmac  # noqa: F401
import secrets  # noqa: F401


def hash_api_secret(secret: str, *, salt: bytes | None = None) -> str:
    """Hash API secret with scrypt (n=16384, r=8, p=1, dklen=32); ValueError if len < 8."""
    return ""


def verify_api_secret(secret: str, stored_hash: str) -> bool:
    """Verify scrypt secret in constant time; return False on malformed inputs."""
    return False


def authenticate_tenant(
    api_key: str | None,
    tenant_hashes: dict[str, str],
    dummy_hash: str,
) -> str | None:
    """Parse '<tenant_id>.<secret>', verify scrypt hash with dummy_hash fallback, return tenant_id or None."""
    return None
