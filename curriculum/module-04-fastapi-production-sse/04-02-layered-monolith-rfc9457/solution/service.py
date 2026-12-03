from __future__ import annotations

from domain import TicketCreate, TicketOut, TicketRepoPort
from errors import ConflictError, ForbiddenError, NotFoundError


class TicketService:
    def __init__(self, repo: TicketRepoPort) -> None:
        self.repo = repo

    def create_ticket(self, payload: TicketCreate) -> TicketOut:
        if self.repo.get(payload.id) is not None:
            raise ConflictError(f"Ticket '{payload.id}' already exists")
        ticket = TicketOut(
            id=payload.id,
            title=payload.title,
            priority=payload.priority,
        )
        self.repo.save(ticket)
        return ticket

    def get_ticket(self, ticket_id: str) -> TicketOut:
        if ticket_id == "restricted":
            raise ForbiddenError("Access to restricted ticket is forbidden")
        found = self.repo.get(ticket_id)
        if found is None:
            raise NotFoundError(f"Ticket '{ticket_id}' was not found")
        return found
