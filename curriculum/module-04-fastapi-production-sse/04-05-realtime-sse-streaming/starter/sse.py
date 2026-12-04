from __future__ import annotations

import asyncio
from collections import deque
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
    def __init__(self, max_queue_size: int = 100, history_size: int = 100) -> None:
        if max_queue_size <= 0:
            raise ValueError("max_queue_size must be > 0")
        if history_size < 0:
            raise ValueError("history_size must be >= 0")
        self._max_queue_size = max_queue_size
        self._subscribers: set[asyncio.Queue[EventItem]] = set()
        self._history: deque[EventItem] = deque(maxlen=history_size)
        self._seq = 0

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self, last_event_id: str | None = None) -> asyncio.Queue[EventItem]:
        _ = last_event_id
        raise NotImplementedError("TODO: register bounded Queue and replay events after last_event_id")

    def unsubscribe(self, queue: asyncio.Queue[EventItem]) -> None:
        raise NotImplementedError("TODO: discard subscriber Queue")

    def publish(
        self,
        event: str,
        data: dict[str, object] | str,
        event_id: str | None = None,
    ) -> EventItem:
        raise NotImplementedError("TODO: record history and enqueue EventItem with bounded backpressure")


async def stream_events(
    request: Request,
    broker: EventBroker,
    *,
    heartbeat_interval: float = 0.05,
    max_events: int | None = None,
    last_event_id: str | None = None,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    _ = request, broker, heartbeat_interval, max_events, last_event_id, on_disconnect
    raise NotImplementedError("TODO: stream SSE frames with replay, heartbeats, and finally cleanup")
    yield ""
