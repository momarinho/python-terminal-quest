import hashlib  # noqa: F401
import hmac  # noqa: F401
import secrets  # noqa: F401


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash password using scrypt (n=16384, r=8, p=1, dklen=32).

    Format: scrypt$16384$8$1$<salt_hex>$<digest_hex>.
    Raises ValueError if password is blank/< 8 chars or explicit salt < 16 bytes.
    """
    return ""


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored scrypt hash using hmac.compare_digest.

    Returns False cleanly (never raises) on malformed or non-scrypt strings.
    """
    return False


def authenticate_user(
    username: str,
    password: str,
    user_hashes: dict[str, str],
    dummy_hash: str,
) -> bool:
    """Authenticate username with timing parity by running verify_password against dummy_hash if missing."""
    return False
