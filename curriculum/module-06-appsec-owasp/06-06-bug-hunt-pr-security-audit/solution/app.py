from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from guards import SecurityAuditError, fetch_with_redirects, resolve_report_file

_TOKENS: dict[str, str] = {
    "tok-alpha": "tenant-a",
    "tok-beta": "tenant-b",
}

_REPORTS: dict[str, dict[str, str]] = {
    "rep-1": {"id": "rep-1", "tenant_id": "tenant-a", "summary": "Tenant A Q4 Ledger"},
    "rep-2": {"id": "rep-2", "tenant_id": "tenant-b", "summary": "Tenant B Secret Merger"},
}


def _require_tenant(authorization: str = Header(default="")) -> str:
    token = authorization.removeprefix("Bearer ").strip()
    tenant = _TOKENS.get(token)
    if tenant is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return tenant


def create_audit_app(
    *,
    base_dir: Path,
    resolver: Callable[[str], list[str]],
    http_fetch: Callable[[str, str], tuple[int, dict[str, str], str]],
) -> FastAPI:
    """Hardened FastAPI app enforcing BOLA isolation, SSRF hop checks, and symlink confinement."""
    app = FastAPI()

    def _get_owned_report(report_id: str, tenant_id: str) -> dict[str, str]:
        record = _REPORTS.get(report_id)
        if record is None or record["tenant_id"] != tenant_id:
            raise HTTPException(status_code=404, detail="Report not found")
        return record

    @app.get("/reports/{report_id}")
    def get_report(report_id: str, tenant_id: str = Depends(_require_tenant)) -> dict[str, str]:
        return _get_owned_report(report_id, tenant_id)

    @app.get("/reports/{report_id}/export")
    def export_report(report_id: str, tenant_id: str = Depends(_require_tenant)) -> dict[str, str]:
        record = _get_owned_report(report_id, tenant_id)
        return {
            "report_id": record["id"],
            "export_csv": f"id,summary\n{record['id']},{record['summary']}",
        }

    @app.get("/artifacts/{file_path:path}")
    def read_artifact(file_path: str, tenant_id: str = Depends(_require_tenant)) -> dict[str, str]:
        try:
            safe_path = resolve_report_file(base_dir / tenant_id, file_path)
        except SecurityAuditError as exc:
            raise HTTPException(status_code=400, detail="Invalid artifact path") from exc
        if not safe_path.is_file():
            raise HTTPException(status_code=404, detail="Artifact not found")
        return {"content": safe_path.read_text(encoding="utf-8")}

    @app.post("/preview")
    def preview_webhook(payload: dict[str, str], tenant_id: str = Depends(_require_tenant)) -> dict[str, str]:
        _ = tenant_id
        url = payload.get("url", "")
        try:
            body = fetch_with_redirects(url, resolver, http_fetch)
        except SecurityAuditError as exc:
            raise HTTPException(status_code=400, detail="Invalid or blocked outbound URL") from exc
        return {"preview": body}

    return app
