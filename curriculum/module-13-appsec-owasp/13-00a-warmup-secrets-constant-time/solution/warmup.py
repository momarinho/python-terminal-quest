import hmac
import secrets


def mint_api_token(nbytes: int = 32) -> str:
    """Return a URL-safe random token; raise ValueError if nbytes < 16."""
    if nbytes < 16:
        raise ValueError("nbytes must be >= 16")
    return secrets.token_urlsafe(nbytes)


def tokens_match(expected: str, provided: str) -> bool:
    """Return False if either stripped token is empty; else constant-time compare stripped values."""
    clean_expected = expected.strip()
    clean_provided = provided.strip()
    if not clean_expected or not clean_provided:
        return False
    return hmac.compare_digest(clean_expected, clean_provided)
