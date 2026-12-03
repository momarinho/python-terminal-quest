from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header

JWT_SECRET = "pyquest-dev-secret-key-32-bytes!!"


@dataclass(frozen=True)
class AuthUser:
    sub: str
    role: str


def create_access_token(
    sub: str,
    role: str,
    secret: str = JWT_SECRET,
    ttl_seconds: int = 300,
) -> str:
    raise NotImplementedError("TODO: encode HS256 JWT with sub, role, iat, exp")


def decode_access_token(token: str, secret: str = JWT_SECRET) -> AuthUser:
    raise NotImplementedError("TODO: decode HS256 JWT and raise HTTPException(401) on error")


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> AuthUser:
    raise NotImplementedError("TODO: parse Bearer token and return AuthUser")


def require_roles(*allowed_roles: str) -> Callable[[AuthUser], AuthUser]:
    allowed = set(allowed_roles)

    def _guard(user: Annotated[AuthUser, Depends(get_current_user)]) -> AuthUser:
        _ = allowed, user
        raise NotImplementedError("TODO: enforce role membership and raise HTTPException(403)")

    return _guard
