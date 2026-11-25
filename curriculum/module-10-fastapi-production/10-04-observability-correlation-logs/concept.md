## Concept: `contextvars` Correlation IDs, Structured Logs & Metrics

Under concurrent `asyncio` requests, thread-local variables bleed across coroutines. Python's **`contextvars.ContextVar`** gives each async task its own isolated request context!

### Safe `ContextVar` Binding inside `@app.middleware("http")`
```python
from contextvars import ContextVar
from fastapi import FastAPI, Request

TRACE_ID_CTX: ContextVar[str | None] = ContextVar("trace_id", default=None)

def attach_trace_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or "generated-uuid"
        token = TRACE_ID_CTX.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            TRACE_ID_CTX.reset(token)
```

* Always reset the `ContextVar` using the returned `token` inside `finally:` so reused worker tasks never leak an earlier request's ID!
* Emit machine-parseable JSON log dictionaries (`request_id`, `method`, `path`, `status_code`, `duration_ms`) and echo `X-Request-ID` in response headers for client support debugging.

### Challenge
Implement `REQUEST_ID_CTX`, `MetricsRegistry`, and `install_observability(app, log_sink, metrics)` in `observability.py` (used by the pre-wired `/work`, `/boom`, and `/metrics` routes in `app.py`).
