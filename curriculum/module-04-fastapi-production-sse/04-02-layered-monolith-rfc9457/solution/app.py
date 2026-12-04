from __future__ import annotations

from typing import Annotated

from domain import InMemoryTicketRepo, TicketCreate, TicketOut, TicketRepoPort
from errors import DomainProblemError
from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from service import TicketService

_DEFAULT_REPO = InMemoryTicketRepo()


def get_repo() -> TicketRepoPort:
    return _DEFAULT_REPO


def get_service(repo: Annotated[TicketRepoPort, Depends(get_repo)]) -> TicketService:
    return TicketService(repo)


def register_problem_handlers(app: FastAPI) -> None:
    """Register RFC 9457 application/problem+json handlers on app."""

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
    register_problem_handlers(app)
    router = APIRouter(prefix="/tickets", tags=["tickets"])

    @router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
    def create_ticket(
        body: TicketCreate,
        svc: Annotated[TicketService, Depends(get_service)],
    ) -> TicketOut:
        return svc.create_ticket(body)

    @router.get("/{ticket_id}", response_model=TicketOut)
    def read_ticket(
        ticket_id: str,
        svc: Annotated[TicketService, Depends(get_service)],
    ) -> TicketOut:
        return svc.get_ticket(ticket_id)

    app.include_router(router)
    return app
