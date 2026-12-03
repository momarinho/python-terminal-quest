## Beginner Warm-Up 1: SHA-256 & HMAC Verification

Distributed APIs fingerprint payloads using deterministic SHA-256 hex digests and authenticate webhook signatures with constant-time `hmac.compare_digest`:

```python
import hashlib
import hmac

def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def check_token_hmac(key: str, body: str, tag: str) -> bool:
    computed = hmac.new(
        key.encode("utf-8"),
        body.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(computed, tag)
```

### Challenge
Open `warmup.py` and implement `sha256_hex(payload)`, `sign_hmac(secret, message)`, and `verify_hmac(secret, message, signature)`.
