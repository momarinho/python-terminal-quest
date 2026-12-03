from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header

GATEWAY_SECRET = "pyquest-gateway-secret-32bytes!"


@dataclass(frozen=True)
class AuthUser:
    sub: str
    role: str


def create_token(sub: str, role: str, ttl_seconds: int = 300) -> str:
    raise NotImplementedError("TODO: sign HS256 JWT with GATEWAY_SECRET")


def get_current_user(authorization: Annotated[str | None, Header()] = None) -> AuthUser:
    raise NotImplementedError("TODO: decode Bearer JWT and raise UnauthorizedError")


def require_roles(*roles: str) -> Callable[[AuthUser], AuthUser]:
    allowed = set(roles)

    def _guard(user: Annotated[AuthUser, Depends(get_current_user)]) -> AuthUser:
        _ = allowed, user
        raise NotImplementedError("TODO: raise ForbiddenError when role is not allowed")

    return _guard
