from __future__ import annotations

from domain import TicketCreate, TicketOut, TicketRepoPort


class TicketService:
    def __init__(self, repo: TicketRepoPort) -> None:
        self.repo = repo

    def create_ticket(self, payload: TicketCreate) -> TicketOut:
        raise NotImplementedError("TODO: enforce uniqueness via ConflictError and save ticket")

    def get_ticket(self, ticket_id: str) -> TicketOut:
        raise NotImplementedError("TODO: enforce ForbiddenError / NotFoundError and return ticket")
