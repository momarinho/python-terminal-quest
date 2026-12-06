import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Annotated, Protocol

from errors import ConflictError, DomainProblemError, NotFoundError
from fastapi import APIRouter, Depends, FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sse import EventBroker, stream_events

REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)


class TicketCreate(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)

    @field_validator("id", "title")
    @classmethod
    def _clean_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be blank")
        return cleaned


class TicketOut(BaseModel):
    id: str
    title: str
    priority: int


class TicketRepoPort(Protocol):
    def save(self, ticket: TicketOut) -> None: ...
    def get(self, ticket_id: str) -> TicketOut | None: ...


class InMemoryTicketRepo:
    def __init__(self) -> None:
        self._items: dict[str, TicketOut] = {}

    def save(self, ticket: TicketOut) -> None:
        self._items[ticket.id] = ticket

    def get(self, ticket_id: str) -> TicketOut | None:
        return self._items.get(ticket_id)


class TicketService:
    def __init__(self, repo: TicketRepoPort, broker: EventBroker) -> None:
        self.repo = repo
        self.broker = broker

    def create_ticket(self, payload: TicketCreate) -> TicketOut:
        if self.repo.get(payload.id) is not None:
            raise ConflictError(f"Ticket '{payload.id}' already exists")
        ticket = TicketOut(
            id=payload.id,
            title=payload.title,
            priority=payload.priority,
        )
        self.repo.save(ticket)
        self.broker.publish(
            "ticket.created",
            {
                "id": ticket.id,
                "title": ticket.title,
                "request_id": REQUEST_ID_CTX.get(),
            },
        )
        return ticket

    def get_ticket(self, ticket_id: str) -> TicketOut:
        found = self.repo.get(ticket_id)
        if found is None:
            raise NotFoundError(f"Ticket '{ticket_id}' was not found")
        return found


def register_problem_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainProblemError)
    async def handle_domain_problem(
        request: Request,
        exc: DomainProblemError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={
                "type": exc.error_type,
                "title": exc.title,
                "status": exc.status_code,
                "detail": exc.detail,
                "instance": request.url.path,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        cleaned_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "urn:problem:validation-error",
                "title": "Validation Failed",
                "status": 422,
                "detail": f"{len(cleaned_errors)} validation error(s) in request",
                "instance": request.url.path,
                "errors": cleaned_errors,
            },
        )


def create_app() -> FastAPI:
    app = FastAPI(title="Ticket Service")
    repo = InMemoryTicketRepo()
    broker = EventBroker()
    service = TicketService(repo, broker)
    register_problem_handlers(app)

    @app.middleware("http")
    async def _correlation_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = (request.headers.get("X-Request-ID") or "").strip() or str(uuid.uuid4())
        token = REQUEST_ID_CTX.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            REQUEST_ID_CTX.reset(token)

    def get_service() -> TicketService:
        return service

    router = APIRouter(prefix="/tickets", tags=["tickets"])

    @router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
    def create_ticket(
        body: TicketCreate,
        svc: Annotated[TicketService, Depends(get_service)],
    ) -> TicketOut:
        return svc.create_ticket(body)

    @router.get("/events/stream")
    async def events_stream(
        request: Request,
        max_events: int | None = None,
    ) -> StreamingResponse:
        return StreamingResponse(
            stream_events(request, broker, max_events=max_events),
            media_type="text/event-stream",
        )

    @router.get("/{ticket_id}", response_model=TicketOut)
    def read_ticket(
        ticket_id: str,
        svc: Annotated[TicketService, Depends(get_service)],
    ) -> TicketOut:
        return svc.get_ticket(ticket_id)

    app.include_router(router)
    return app
