from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from observability import REQUEST_ID_CTX, MetricsRegistry, install_observability
from security import AuthUser, get_current_user, require_roles


def create_app(
    log_sink: list[dict[str, object]] | None = None,
    metrics: MetricsRegistry | None = None,
) -> FastAPI:
    app = FastAPI(title="Auth RBAC & Observability Gateway")
    logs = log_sink if log_sink is not None else []
    registry = metrics if metrics is not None else MetricsRegistry()
    install_observability(app, logs, registry)

    @app.get("/me")
    def read_me(user: Annotated[AuthUser, Depends(get_current_user)]) -> dict[str, str | None]:
        return {"sub": user.sub, "role": user.role, "request_id": REQUEST_ID_CTX.get()}

    @app.get("/admin/audit")
    def read_admin_audit(
        user: Annotated[AuthUser, Depends(require_roles("admin"))],
    ) -> dict[str, str | None]:
        return {"audit": "ok", "actor": user.sub, "request_id": REQUEST_ID_CTX.get()}

    @app.get("/boom")
    def do_boom() -> None:
        raise HTTPException(status_code=500, detail="boom")

    @app.get("/metrics")
    def read_metrics() -> dict[str, object]:
        return registry.snapshot()

    return app
