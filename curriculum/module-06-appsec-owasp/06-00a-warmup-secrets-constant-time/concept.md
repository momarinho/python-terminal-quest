## Beginner Warm-Up 1: CSPRNG Tokens & Constant-Time Equality

Standard `random` is predictable from seed/state and **must never** be used for API keys or session cookies. Always use Python's `secrets` module (backed by the OS CSPRNG), and compare sensitive tokens with `hmac.compare_digest` to prevent byte-by-byte timing side channels.

### Analogous Example: Session Cookies & Webhook Headers
```python
import hmac
import secrets

def generate_session_cookie(num_bytes: int = 24) -> str:
    if num_bytes < 16:
        raise ValueError("num_bytes must be at least 16 bytes")
    return secrets.token_urlsafe(num_bytes)

def check_webhook_sig(expected_sig: str, header_sig: str) -> bool:
    if not expected_sig.strip() or not header_sig.strip():
        return False
    return hmac.compare_digest(expected_sig.strip(), header_sig.strip())
```

### Required Contracts (`warmup.py`)
- `mint_api_token(nbytes: int = 32) -> str`: Raise `ValueError` if `nbytes < 16`; otherwise return `secrets.token_urlsafe(nbytes)`.
- `tokens_match(expected: str, provided: str) -> bool`: Return `False` if either stripped string is empty; otherwise strip outer whitespace on both and compare via `hmac.compare_digest`.
