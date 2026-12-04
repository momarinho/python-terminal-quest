from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI
from pydantic import BaseModel, Field
from sse import EventBroker


class PublishEventIn(BaseModel):
    event: str = Field(min_length=1)
    data: dict[str, object]


def create_app(
    broker: EventBroker | None = None,
    *,
    heartbeat_interval: float = 0.05,
    on_disconnect: Callable[[], None] | None = None,
) -> FastAPI:
    app = FastAPI(title="Real-Time SSE Gateway")
    _ = broker, heartbeat_interval, on_disconnect
    # TODO: mount POST /events (201) and GET /events/stream (text/event-stream, Last-Event-ID replay)
    return app
