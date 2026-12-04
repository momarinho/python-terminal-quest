## Modular Monolith (`api -> service -> domain -> repo`) & RFC 9457 Problem Details

Production FastAPI services separate HTTP transport (`app.py`), business rules (`service.py`), domain contracts (`domain.py`), and pure-Python domain errors (`errors.py`). Keeping HTTP imports and exceptions out of `errors.py`, `service.py`, and `domain.py` lets you unit-test business rules without ASGI, swap repositories via `app.dependency_overrides`, and translate failures into uniform **RFC 9457** `application/problem+json` payloads in the API layer.

### Architecture & Explicit Contracts

1. **`domain.py` (pre-provided):**
   * `TicketCreate(BaseModel)`: `id: str` (`min_length=1`, stripped, non-blank), `title: str` (`min_length=1`, stripped, non-blank), `priority: int = Field(default=3, ge=1, le=5)`.
   * `TicketOut(BaseModel)`: `id: str`, `title: str`, `priority: int`.
   * `TicketRepoPort(Protocol)` and `InMemoryTicketRepo`: `save(ticket: TicketOut) -> None` and `get(ticket_id: str) -> TicketOut | None`.

2. **`errors.py` (Pure-Python Domain Exceptions — zero `fastapi`/`starlette` imports):**
   * `DomainProblemError(Exception)` with class attributes `status_code = 400`, `error_type = "urn:problem:bad-request"`, `title = "Bad Request"`, and `__init__(self, detail: str)`.
   * Subclasses:
     * `NotFoundError`: `status_code = 404`, `error_type = "urn:problem:not-found"`, `title = "Resource Not Found"`.
     * `ConflictError`: `status_code = 409`, `error_type = "urn:problem:conflict"`, `title = "Conflict"`.
     * `ForbiddenError`: `status_code = 403`, `error_type = "urn:problem:forbidden"`, `title = "Forbidden"`.
   * `errors.py` stays framework-agnostic (verified by AST import checks); HTTP translation lives in `app.py`.

3. **`service.py` (`TicketService` — zero `fastapi`/`starlette` imports):**
   * `create_ticket(self, payload: TicketCreate) -> TicketOut`: if `self.repo.get(payload.id)` exists, raise `ConflictError`; otherwise save and return `TicketOut`.
   * `get_ticket(self, ticket_id: str) -> TicketOut`: if `ticket_id == "restricted"`, raise `ForbiddenError`; if missing from repo, raise `NotFoundError`; otherwise return the `TicketOut`.

4. **`app.py` (`Depends` Wiring, Routes & RFC 9457 Handlers):**
   * `get_repo() -> TicketRepoPort` and `get_service(repo: Annotated[TicketRepoPort, Depends(get_repo)]) -> TicketService`.
   * `register_problem_handlers(app: FastAPI) -> None`:
     * `@app.exception_handler(DomainProblemError)` returns `JSONResponse` with `media_type="application/problem+json"`, `status_code=exc.status_code`, and JSON keys `type`, `title`, `status`, `detail`, `instance` (`request.url.path`).
     * `@app.exception_handler(RequestValidationError)` returns HTTP `422` with `media_type="application/problem+json"`, `type="urn:problem:validation-error"`, `title="Validation Failed"`, `status=422`, `detail`, `instance=request.url.path`, and `errors` (each item containing `loc` as a `list`, `msg`, and `type`).
   * `create_app() -> FastAPI`: calls `register_problem_handlers(app)` and exposes `POST /tickets` (`201`, `TicketOut`) and `GET /tickets/{ticket_id}` (`200`, `TicketOut`) using `Depends(get_service)`.

### Module Progression Note (`04-02 -> 04-03 -> 04-07`)
Here you establish pure-Python domain errors and centralized RFC 9457 handlers. In **04-03**, we temporarily scope down to standard `HTTPException` (`401`/`403`) so you can focus purely on PyJWT verification, RBAC dependencies, and `contextvars` middleware mechanics; in **04-07 (Boss Fight)**, you unify both patterns—converting JWT/RBAC and rate-limit failures back into RFC 9457 `GatewayProblemError` responses enriched with `REQUEST_ID_CTX`.
