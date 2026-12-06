from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class EventItem:
    id: str
    event: str
    data: dict[str, object] | str


def format_sse_event(item: EventItem) -> str:
    """Format an EventItem as an SSE frame ending with a blank line."""
    _ = item
    raise NotImplementedError("Implement format_sse_event")


def format_sse_heartbeat(comment: str = "heartbeat") -> str:
    return f": {comment}\n\n"


class EventBroker:
    def __init__(self, max_queue_size: int = 100, history_size: int = 100) -> None:
        self._max_queue_size = max_queue_size
        self._history_size = history_size
        self._subscribers: set[asyncio.Queue[EventItem]] = set()

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self, last_event_id: str | None = None) -> asyncio.Queue[EventItem]:
        """Register a bounded subscriber queue and replay history items after last_event_id."""
        _ = last_event_id
        raise NotImplementedError("Implement EventBroker.subscribe")

    def unsubscribe(self, queue: asyncio.Queue[EventItem]) -> None:
        self._subscribers.discard(queue)

    def publish(
        self,
        event: str,
        data: dict[str, object] | str,
        event_id: str | None = None,
    ) -> EventItem:
        """Record event in history and broadcast to active subscriber queues."""
        _ = (event, data, event_id)
        raise NotImplementedError("Implement EventBroker.publish")


async def stream_events(
    request: Request,
    broker: EventBroker,
    *,
    heartbeat_interval: float = 0.05,
    max_events: int | None = None,
    last_event_id: str | None = None,
) -> AsyncIterator[str]:
    """Yield formatted SSE events/heartbeats and always unsubscribe on exit."""
    _ = (request, broker, heartbeat_interval, max_events, last_event_id)
    if False:
        yield ""
    raise NotImplementedError("Implement stream_events")
