from __future__ import annotations

from contextvars import ContextVar
from typing import Protocol

from fastapi import FastAPI
from pydantic import BaseModel, Field

REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)


class TicketCreate(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    priority: int = Field(default=3, ge=1, le=5)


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


def create_app() -> FastAPI:
    """Build FastAPI app with X-Request-ID middleware, RFC 9457 handlers, ticket routes, and SSE stream."""
    raise NotImplementedError("Implement create_app")
