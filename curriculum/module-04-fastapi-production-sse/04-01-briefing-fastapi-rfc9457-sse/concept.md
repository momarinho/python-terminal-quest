## Briefing: Production FastAPI, RFC 9457, `contextvars` & Real-Time SSE

Shipping FastAPI to production requires more than `@app.get` decorators. You need clear architectural boundaries, uniform machine-readable errors, async-safe request correlation, defensive caching/rate-limiting, and real-time streaming that cleans up cleanly on disconnect.

### 1. Layered Modular Monolith (`api -> service -> domain -> repo`)
- **API layer (`app.py`):** Declares routes, Pydantic request/response contracts, status codes (`201`, `200`, `429`), and `Depends(...)` wiring. Tests can swap adapters with `app.dependency_overrides[get_repo]`.
- **Service & Domain (`service.py`, `domain.py`):** Holds business rules, `Protocol` repository ports, and domain exceptions—zero imports from `fastapi` or database drivers.

### 2. RFC 9457 Problem Details (`application/problem+json`)
RFC 9457 (which updated RFC 7807) standardizes HTTP error payloads with `Content-Type: application/problem+json` and canonical members:
- `type` (URI/URN error identifier, e.g. `urn:problem:conflict`), `title`, `status`, `detail`, `instance` (`request.url.path`), plus safe extension members like `request_id` or validation `errors`.
- Centralize `DomainProblemError`, `RequestValidationError`, and `500` handlers in one module so stack traces and internal DSNs never leak to callers.

### 3. `contextvars` Request Correlation & Middleware
- Store per-request `X-Request-ID` in a `contextvars.ContextVar` so downstream services and structured JSON logs read the active trace ID without threading it through every function signature.
- **Golden rule:** Always capture `token = REQUEST_ID_CTX.set(req_id)` and restore `REQUEST_ID_CTX.reset(token)` inside `finally:` so exceptions never leak trace IDs across requests.

### 4. Server-Sent Events (SSE) Wire Anatomy
- Serve incremental updates with `media_type="text/event-stream"` and `Cache-Control: no-cache`.
- Each event frame uses `id:`, `event:`, and `data:` lines ended by `\n\n`; keep idle connections alive across proxies with `: heartbeat\n\n` comments.
- Always check `await request.is_disconnected()` and unsubscribe subscriber queues inside `try ... finally:` (handling `asyncio.CancelledError` cleanly) so disconnected clients never leak memory.
