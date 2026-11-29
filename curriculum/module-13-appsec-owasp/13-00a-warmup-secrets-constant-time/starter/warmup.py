import hmac  # noqa: F401
import secrets  # noqa: F401


def mint_api_token(nbytes: int = 32) -> str:
    """Return a URL-safe random token; raise ValueError if nbytes < 16."""
    return ""


def tokens_match(expected: str, provided: str) -> bool:
    """Return False if either stripped token is empty; else constant-time compare stripped values."""
    return False
