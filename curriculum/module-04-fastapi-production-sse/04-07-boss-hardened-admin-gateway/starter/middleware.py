from __future__ import annotations

from fastapi import FastAPI


def install_request_context_middleware(
    app: FastAPI,
    audit_sink: list[dict[str, object]],
) -> None:
    """Install middleware setting REQUEST_ID_CTX, X-Request-ID header, audit logs, and finally reset."""
    _ = app, audit_sink
    raise NotImplementedError("TODO: install request context middleware")
