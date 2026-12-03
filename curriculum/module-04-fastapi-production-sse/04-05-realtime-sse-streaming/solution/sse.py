from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class EventItem:
    id: str
    event: str
    data: dict[str, object] | str


def format_sse_event(item: EventItem) -> str:
    payload = json.dumps(item.data) if isinstance(item.data, dict) else str(item.data)
    data_lines = payload.splitlines() or [""]
    lines = [
        f"id: {item.id}",
        f"event: {item.event}",
        *[f"data: {line}" for line in data_lines],
    ]
    return "\n".join(lines) + "\n\n"


def format_sse_heartbeat(comment: str = "heartbeat") -> str:
    return f": {comment}\n\n"


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[EventItem]] = set()
        self._seq = 0

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[EventItem]:
        queue: asyncio.Queue[EventItem] = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[EventItem]) -> None:
        self._subscribers.discard(queue)

    def publish(
        self,
        event: str,
        data: dict[str, object] | str,
        event_id: str | None = None,
    ) -> EventItem:
        self._seq += 1
        item = EventItem(
            id=event_id or f"evt-{self._seq}",
            event=event,
            data=data,
        )
        for queue in list(self._subscribers):
            queue.put_nowait(item)
        return item


async def stream_events(
    request: Request,
    broker: EventBroker,
    *,
    heartbeat_interval: float = 0.05,
    max_events: int | None = None,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    queue = broker.subscribe()
    sent = 0
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                item = await asyncio.wait_for(queue.get(), timeout=heartbeat_interval)
            except TimeoutError:
                yield format_sse_heartbeat()
                continue

            yield format_sse_event(item)
            sent += 1
            if max_events is not None and sent >= max_events:
                break
    finally:
        broker.unsubscribe(queue)
        if on_disconnect is not None:
            on_disconnect()
