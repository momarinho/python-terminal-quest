from __future__ import annotations

from typing import Annotated

from domain import InMemoryTicketRepo, TicketRepoPort
from fastapi import Depends, FastAPI
from service import TicketService

_DEFAULT_REPO = InMemoryTicketRepo()


def get_repo() -> TicketRepoPort:
    return _DEFAULT_REPO


def get_service(repo: Annotated[TicketRepoPort, Depends(get_repo)]) -> TicketService:
    return TicketService(repo)


def register_problem_handlers(app: FastAPI) -> None:
    """Register RFC 9457 application/problem+json handlers on app."""
    _ = app
    raise NotImplementedError("TODO: register DomainProblemError and RequestValidationError handlers")


def create_app() -> FastAPI:
    app = FastAPI(title="Ticket Service")
    # TODO: call register_problem_handlers(app) and mount POST /tickets (201) + GET /tickets/{ticket_id}
    return app
