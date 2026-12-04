from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from auth import authenticate_tenant, hash_api_secret
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from ssrf_guard import pin_webhook_url
from vault import read_tenant_artifact, save_tenant_artifact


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
    fetcher: Callable[[str, str], object] | None = None,
) -> FastAPI:
    """Build hardened FastAPI app with security headers middleware, X-API-Key auth, SSRF guard & tenant vault."""
    app = FastAPI(title="Hardened Webhook & Vault API")
    effective_dummy = dummy_hash or hash_api_secret("dummy-timing-calibration-secret")
    webhooks_seq = 0

    @app.middleware("http")
    async def _security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    def require_tenant(x_api_key: Annotated[str | None, Header()] = None) -> str:
        tenant_id = authenticate_tenant(x_api_key, tenant_hashes, effective_dummy)
        if tenant_id is None:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        return tenant_id

    @app.post("/webhooks", status_code=status.HTTP_201_CREATED)
    def register_webhook(
        payload: WebhookCreate,
        tenant_id: Annotated[str, Depends(require_tenant)],
    ) -> dict[str, object]:
        nonlocal webhooks_seq
        try:
            clean_url, pinned_ip = pin_webhook_url(payload.url, resolver)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid or blocked webhook URL") from exc
        if fetcher is not None:
            fetcher(clean_url, pinned_ip)
        webhooks_seq += 1
        return {"id": webhooks_seq, "tenant_id": tenant_id, "url": clean_url}

    @app.post("/artifacts", status_code=status.HTTP_201_CREATED)
    def store_artifact(
        payload: ArtifactCreate,
        tenant_id: Annotated[str, Depends(require_tenant)],
    ) -> dict[str, object]:
        raw = payload.content.encode("utf-8")
        try:
            save_tenant_artifact(vault_dir, tenant_id, payload.name, raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid artifact payload or path") from exc
        return {"tenant_id": tenant_id, "name": payload.name, "size_bytes": len(raw)}

    @app.get("/artifacts/{name:path}")
    def fetch_artifact(
        name: str,
        tenant_id: Annotated[str, Depends(require_tenant)],
    ) -> dict[str, object]:
        try:
            raw = read_tenant_artifact(vault_dir, tenant_id, name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid artifact path") from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Artifact not found") from exc
        return {"tenant_id": tenant_id, "name": name, "content": raw.decode("utf-8")}

    return app
