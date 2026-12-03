from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class EventItem:
    id: str
    event: str
    data: dict[str, object] | str


def format_sse_event(item: EventItem) -> str:
    raise NotImplementedError("TODO: format id:, event:, data: lines terminated by blank line")


def format_sse_heartbeat(comment: str = "heartbeat") -> str:
    raise NotImplementedError("TODO: format SSE comment frame ': <comment>\\n\\n'")


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[EventItem]] = set()
        self._seq = 0

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[EventItem]:
        raise NotImplementedError("TODO: register and return subscriber Queue")

    def unsubscribe(self, queue: asyncio.Queue[EventItem]) -> None:
        raise NotImplementedError("TODO: discard subscriber Queue")

    def publish(
        self,
        event: str,
        data: dict[str, object] | str,
        event_id: str | None = None,
    ) -> EventItem:
        raise NotImplementedError("TODO: enqueue EventItem to active subscribers")


async def stream_events(
    request: Request,
    broker: EventBroker,
    *,
    heartbeat_interval: float = 0.05,
    max_events: int | None = None,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    _ = request, broker, heartbeat_interval, max_events, on_disconnect
    raise NotImplementedError("TODO: stream SSE frames with heartbeats and finally cleanup")
    yield ""
