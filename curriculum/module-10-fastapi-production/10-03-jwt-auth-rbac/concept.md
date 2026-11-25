## Concept: JWT Authentication & RBAC (`401` vs. `403`)

Authentication and authorization return **distinct** HTTP status codes:
* **`401 Unauthorized`:** Missing, malformed, tampered, or expired credentials (*"Who are you?"*).
* **`403 Forbidden`:** Valid identity, insufficient permissions/role (*"I know who you are, and you can't access this"*).

### HS256 Tokens, `Header()` Extraction & Dependency Factories
```python
from datetime import UTC, datetime, timedelta
from typing import Annotated
import jwt
from fastapi import Depends, Header, HTTPException

def mint_token(user_id: str, role: str, secret: str, ttl_seconds: int = 300) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def parse_token(token: str, secret: str) -> dict[str, object]:
    try:
        return jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub", "role", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

def read_principal(authorization: Annotated[str | None, Header()] = None) -> AuthPrincipal:
    # extract Bearer token and call parse_token(...)
    ...

def allow_roles(*allowed: str):
    def _guard(principal: Annotated[AuthPrincipal, Depends(read_principal)]) -> AuthPrincipal:
        if principal.role not in allowed:
            raise HTTPException(status_code=403, detail="Forbidden")
        return principal
    return _guard
```

### Challenge
Implement `AuthUser`, `create_access_token`, `decode_access_token`, `get_current_user`, and `require_roles(*allowed_roles)` in `security.py`, and wire `/me` (any authenticated user) + `/admin/audit` (`admin` role only) in `app.py`.
