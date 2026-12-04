from __future__ import annotations

import asyncio
import contextlib
import json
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


def _enqueue_bounded(queue: asyncio.Queue[EventItem], item: EventItem) -> None:
    try:
        queue.put_nowait(item)
    except asyncio.QueueFull:
        with contextlib.suppress(asyncio.QueueEmpty):
            queue.get_nowait()
        queue.put_nowait(item)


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
        queue: asyncio.Queue[EventItem] = asyncio.Queue(maxsize=self._max_queue_size)
        target_id = last_event_id.strip() if last_event_id else ""
        if target_id:
            history = list(self._history)
            for idx, item in enumerate(history):
                if item.id == target_id:
                    for missed in history[idx + 1 :]:
                        _enqueue_bounded(queue, missed)
                    break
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
        self._history.append(item)
        for queue in list(self._subscribers):
            _enqueue_bounded(queue, item)
        return item


async def stream_events(
    request: Request,
    broker: EventBroker,
    *,
    heartbeat_interval: float = 0.05,
    max_events: int | None = None,
    last_event_id: str | None = None,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    resolved_last_id = last_event_id
    if resolved_last_id is None:
        headers = getattr(request, "headers", None)
        if headers is not None:
            resolved_last_id = headers.get("Last-Event-ID")
    queue = broker.subscribe(last_event_id=resolved_last_id)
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
