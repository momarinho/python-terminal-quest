## Boss Fight: Hardened Admin Gateway & Real-Time Audit SSE Stream

Combine every production pattern from Module 4 into one hardened multi-file FastAPI Admin Gateway (`errors.py`, `security.py`, `rate_limiter.py`, `middleware.py`, `app.py`).

### Multi-File Contract

1. **`errors.py` (RFC 9457 & `REQUEST_ID_CTX`):**
   * `REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("gateway_request_id", default=None)`
   * `GatewayProblemError` base exception and subclasses:
     * `UnauthorizedError` (`401`, `"urn:gateway:unauthorized"`, `"Unauthorized"`)
     * `ForbiddenError` (`403`, `"urn:gateway:forbidden"`, `"Forbidden"`)
     * `NotFoundError` (`404`, `"urn:gateway:not-found"`, `"Not Found"`)
     * `ConflictError` (`409`, `"urn:gateway:conflict"`, `"Conflict"`)
     * `RateLimitError(detail, retry_after: int = 1)` (`429`, `"urn:gateway:rate-limited"`, `"Too Many Requests"`)
   * `register_problem_handlers(app)`: registers handlers for `GatewayProblemError` (including `Retry-After` header when `isinstance(exc, RateLimitError)`) and `RequestValidationError` (`422`, `"urn:gateway:validation-error"`, `"errors"` list). Every error returns `media_type="application/problem+json"` with `type`, `title`, `status`, `detail`, `instance`, and `request_id`.

2. **`security.py` (PyJWT HS256 & RBAC):**
   * `AuthUser(sub: str, role: str)`, `create_token(sub, role, ttl_seconds=300)` (secret `"pyquest-gateway-secret-32bytes!"`), `get_current_user`, and `require_roles(*roles)` raising `UnauthorizedError` (`401`) or `ForbiddenError` (`403`).

3. **`rate_limiter.py` (pre-provided `SlidingWindowRateLimiter`):**
   * `SlidingWindowRateLimiter(limit: int = 100, window_seconds: float = 60.0, clock=time.monotonic)` exposing `allow(client_key: str) -> tuple[bool, int]`.

4. **`middleware.py` (`X-Request-ID` & Audit Sink):**
   * `install_request_context_middleware(app, audit_sink)`: reads/generates `X-Request-ID`, sets `REQUEST_ID_CTX`, injects `X-Request-ID` response header, appends `{"request_id", "method", "path", "status_code", "duration_ms"}` to `audit_sink`, and resets `REQUEST_ID_CTX` in `finally:`.

5. **`app.py` (`create_app` & Audit SSE Broker):**
   * `AuditEventBroker`: `subscribe()`, `unsubscribe(queue)`, `publish(event, data)`, and `active_subscribers` property.
   * `create_app(audit_sink=None, rate_limiter=None, audit_broker=None, heartbeat_interval=0.05) -> FastAPI`:
     * `GET /health` -> `{"status": "ok"}` (unauthenticated health probe).
     * Enforce `rate_limiter.allow(X-Client-ID or "anon")` on `/admin/*` endpoints (raising `RateLimitError` on limit exceeded).
     * `POST /admin/policies` (`201`, role `"admin"`): validates `PolicyCreate(policy_id, rate_limit > 0)`, raises `ConflictError` on duplicate, stores and returns `{"policy_id", "rate_limit", "created_by", "request_id"}`, and publishes `event="policy.created"` to `audit_broker`.
     * `GET /admin/policies/{policy_id}` (`200`, roles `"admin"`, `"auditor"`): returns policy or raises `NotFoundError`.
     * `GET /admin/audit/stream` (`200`, roles `"admin"`, `"auditor"`, optional `max_events: int | None`): streams `text/event-stream` (`Cache-Control: no-cache`) with `id:`, `event:`, `data:` frames and `: heartbeat\n\n` keepalives, unsubscribing in `finally:` on disconnect or cancellation.
