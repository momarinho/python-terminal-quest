from collections.abc import Awaitable, Callable  # noqa: F401
from pathlib import Path
from typing import Annotated  # noqa: F401

from auth import authenticate_tenant, hash_api_secret  # noqa: F401
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status  # noqa: F401
from pydantic import BaseModel, ConfigDict, Field
from ssrf_guard import validate_webhook_url  # noqa: F401
from vault import read_tenant_artifact, save_tenant_artifact  # noqa: F401


class WebhookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1)


class ArtifactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    content: str


def create_app(
    *,
    tenant_hashes: dict[str, str],
    vault_dir: Path,
    resolver: Callable[[str], list[str]],
    dummy_hash: str | None = None,
) -> FastAPI:
    """Build hardened FastAPI app with security headers middleware, X-API-Key auth, SSRF guard & tenant vault."""
    app = FastAPI(title="Hardened Webhook & Vault API")
    # TODO: install middleware for X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Cache-Control: no-store
    # TODO: authenticate X-API-Key (401), wire POST /webhooks (201/400), POST /artifacts (201/400), GET /artifacts/{name} (200/400/404)
    return app
