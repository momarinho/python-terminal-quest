import hashlib
import hmac
import secrets

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_DKLEN = 32


def hash_api_secret(secret: str, *, salt: bytes | None = None) -> str:
    """Hash API secret with scrypt (n=16384, r=8, p=1, dklen=32); ValueError if len < 8."""
    if not isinstance(secret, str) or not secret.strip() or len(secret) < 8:
        raise ValueError("API secret must be at least 8 non-whitespace characters")
    actual_salt = salt if salt is not None else secrets.token_bytes(16)
    if len(actual_salt) < 16:
        raise ValueError("Salt must be at least 16 bytes")
    derived = hashlib.scrypt(
        secret.encode("utf-8"),
        salt=actual_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${actual_salt.hex()}${derived.hex()}"


def verify_api_secret(secret: str, stored_hash: str) -> bool:
    """Verify scrypt secret in constant time; return False on malformed inputs."""
    if not isinstance(secret, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        if n <= 1 or r <= 0 or p <= 0:
            return False
        salt_bytes = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        if not salt_bytes or not expected:
            return False
        derived = hashlib.scrypt(
            secret.encode("utf-8"),
            salt=salt_bytes,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (ValueError, OverflowError):
        return False
    return hmac.compare_digest(derived, expected)


def authenticate_tenant(
    api_key: str | None,
    tenant_hashes: dict[str, str],
    dummy_hash: str,
) -> str | None:
    """Parse '<tenant_id>.<secret>' (exactly one dot), verify scrypt hash with dummy_hash fallback."""
    cleaned_key = api_key.strip() if api_key else ""
    if cleaned_key.count(".") != 1:
        verify_api_secret("dummy-check", dummy_hash)
        return None
    tenant_id, secret = cleaned_key.split(".", 1)
    if not tenant_id or not secret:
        verify_api_secret("dummy-check", dummy_hash)
        return None
    stored = tenant_hashes.get(tenant_id)
    if stored is None:
        verify_api_secret(secret, dummy_hash)
        return None
    return tenant_id if verify_api_secret(secret, stored) else None
