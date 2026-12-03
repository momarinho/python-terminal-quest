from __future__ import annotations

from typing import Annotated

from domain import InMemoryTicketRepo, TicketCreate, TicketOut, TicketRepoPort
from errors import register_problem_handlers
from fastapi import APIRouter, Depends, FastAPI, status
from service import TicketService

_DEFAULT_REPO = InMemoryTicketRepo()


def get_repo() -> TicketRepoPort:
    return _DEFAULT_REPO


def get_service(repo: Annotated[TicketRepoPort, Depends(get_repo)]) -> TicketService:
    return TicketService(repo)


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
