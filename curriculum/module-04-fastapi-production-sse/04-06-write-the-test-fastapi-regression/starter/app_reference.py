from __future__ import annotations

import contextvars
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

_request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id",
    default="",
)


def create_reference_app(fault_mode: str | None = None) -> FastAPI:
    """Build either the fixed FastAPI service or a targeted regression fault variant."""
    app = FastAPI()
    leaked_worker_trace: dict[str, str] = {"request_id": ""}

    @app.middleware("http")
    async def correlation_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID")
        if fault_mode == "context_leak":
            # Bug: uses mutable shared worker state without try/finally reset on exceptions.
            req_id = (
                incoming_id
                or leaked_worker_trace["request_id"]
                or f"req-{uuid.uuid4().hex[:8]}"
            )
            leaked_worker_trace["request_id"] = req_id
            _request_id_ctx.set(req_id)
            response = await call_next(request)
            leaked_worker_trace["request_id"] = ""
            response.headers["X-Request-ID"] = req_id
            return response

        req_id = incoming_id or f"req-{uuid.uuid4().hex[:8]}"
        token = _request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            _request_id_ctx.reset(token)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = request.headers.get("X-Request-ID") or _request_id_ctx.get() or "unknown"
        if fault_mode == "rfc9457_leak":
            # Bug: omits application/problem+json and leaks internal exception details.
            return JSONResponse(
                status_code=500,
                content={"error": str(exc)},
                headers={"X-Request-ID": req_id},
            )

        return JSONResponse(
            status_code=500,
            media_type="application/problem+json",
            content={
                "type": "https://errors.pyquest.dev/internal-error",
                "title": "Internal Server Error",
                "status": 500,
                "detail": "An unexpected internal error occurred.",
                "instance": req_id,
            },
            headers={"X-Request-ID": req_id},
        )

    @app.get("/orders/ok")
    async def read_ok() -> dict[str, str]:
        req_id = (
            leaked_worker_trace["request_id"]
            if fault_mode == "context_leak" and leaked_worker_trace["request_id"]
            else _request_id_ctx.get()
        )
        return {"status": "ok", "request_id": req_id}

    @app.get("/orders/crash")
    async def trigger_crash() -> dict[str, str]:
        raise RuntimeError("DB failure on postgres://admin:supersecret@db.internal:5432/prod")

    return app
