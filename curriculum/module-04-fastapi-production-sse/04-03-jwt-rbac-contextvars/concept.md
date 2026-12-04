## PyJWT Authentication, RBAC (401 vs 403) & `contextvars` Observability

Production APIs must distinguish **authentication** (`401 Unauthorized`: who are you?) from **authorization** (`403 Forbidden`: you are authenticated, but lack the role), while propagating `X-Request-ID` safely across concurrent async handlers using `contextvars.ContextVar`.

> **Pedagogical Transition (`04-02 -> 04-03 -> 04-07`):** In `04-02`, you built RFC 9457 `application/problem+json` exception handlers. Here in `04-03`, we deliberately step back to FastAPI's built-in `HTTPException` (`401` / `403`) so you can isolate PyJWT claim verification, RBAC dependency factories, and `contextvars` middleware lifecycle without repeating RFC 9457 wiring. In the `04-07` Boss Fight, you will unify both—translating JWT/RBAC (`UnauthorizedError`, `ForbiddenError`), validation, and rate-limit failures into RFC 9457 responses tagged with `REQUEST_ID_CTX`.

### Explicit Contracts

1. **`security.py` (PyJWT HS256 & RBAC):**
   * `JWT_SECRET = "pyquest-dev-secret-key-32-bytes!!"`
   * `AuthUser(sub: str, role: str)` frozen dataclass.
   * `create_access_token(sub: str, role: str, secret: str = JWT_SECRET, ttl_seconds: int = 300) -> str`: encodes `{"sub", "role", "iat", "exp"}` using `HS256`.
   * `decode_access_token(token: str, secret: str = JWT_SECRET) -> AuthUser`: decodes with `algorithms=["HS256"]` and `options={"require": ["exp", "sub", "role"]}`. On `jwt.PyJWTError` or non-string claims, raise `HTTPException(status_code=401, ...)`.
   * `get_current_user(authorization: Annotated[str | None, Header()] = None) -> AuthUser`: validates `Bearer <token>` header; raises `HTTPException(401)` if missing or malformed.
   * `require_roles(*allowed_roles: str) -> Callable[[AuthUser], AuthUser]`: dependency factory using `Depends(get_current_user)`; raises `HTTPException(403)` when `user.role` is not in `allowed_roles`.

2. **`observability.py` (`contextvars`, Structured Logs & Metrics):**
   * `REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)`.
   * `MetricsRegistry` (pre-provided in starter): tracks `requests_total`, `errors_total` (`status_code >= 400`), `by_path`, and exposes `snapshot()`.
   * `install_observability(app: FastAPI, log_sink: list[dict[str, object]], metrics: MetricsRegistry) -> None`:
     * `@app.middleware("http")` reads stripped `X-Request-ID` header or generates `str(uuid.uuid4())`.
     * Sets `token = REQUEST_ID_CTX.set(req_id)`, sets `response.headers["X-Request-ID"] = req_id`, and inside `finally:` records `metrics.record(request.url.path, status_code)`, appends `{"request_id", "method", "path", "status_code", "duration_ms"}` to `log_sink`, and calls `REQUEST_ID_CTX.reset(token)`.

3. **`app.py` (pre-provided routes):**
   * `GET /me` -> `{"sub": user.sub, "role": user.role, "request_id": REQUEST_ID_CTX.get()}` (any valid token).
   * `GET /admin/audit` -> `{"audit": "ok", "actor": user.sub, "request_id": REQUEST_ID_CTX.get()}` (`"admin"` role only).
   * `GET /boom` -> raises `HTTPException(500)` to verify `finally:` context reset and `errors_total`.
   * `GET /metrics` -> returns `registry.snapshot()`.
