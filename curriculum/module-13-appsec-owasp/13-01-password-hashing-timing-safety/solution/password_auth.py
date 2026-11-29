import hashlib
import hmac
import secrets

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_DKLEN = 32


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash password using scrypt (n=16384, r=8, p=1, dklen=32).

    Format: scrypt$16384$8$1$<salt_hex>$<digest_hex>.
    Raises ValueError if password is blank/< 8 chars or explicit salt < 16 bytes.
    """
    if not isinstance(password, str) or not password.strip() or len(password) < 8:
        raise ValueError("Password must be at least 8 non-whitespace characters")
    actual_salt = salt if salt is not None else secrets.token_bytes(16)
    if len(actual_salt) < 16:
        raise ValueError("Salt must be at least 16 bytes")

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=actual_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${actual_salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored scrypt hash using hmac.compare_digest.

    Returns False cleanly (never raises) on malformed or non-scrypt strings.
    """
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        if n <= 1 or r <= 0 or p <= 0:
            return False
        salt_bytes = bytes.fromhex(parts[4])
        expected_digest = bytes.fromhex(parts[5])
        if not salt_bytes or not expected_digest:
            return False
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt_bytes,
            n=n,
            r=r,
            p=p,
            dklen=len(expected_digest),
        )
    except (ValueError, OverflowError):
        return False
    return hmac.compare_digest(derived, expected_digest)


def authenticate_user(
    username: str,
    password: str,
    user_hashes: dict[str, str],
    dummy_hash: str,
) -> bool:
    """Authenticate username with timing parity by running verify_password against dummy_hash if missing."""
    stored = user_hashes.get(username)
    if stored is None:
        verify_password(password, dummy_hash)
        return False
    return verify_password(password, stored)
