from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import FastAPI, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sse import EventBroker, stream_events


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
    active_broker = broker if broker is not None else EventBroker()

    @app.post("/events", status_code=status.HTTP_201_CREATED)
    def publish_event(body: PublishEventIn) -> dict[str, object]:
        item = active_broker.publish(body.event, body.data)
        return {"id": item.id, "event": item.event, "data": item.data}

    @app.get("/events/stream")
    async def events_stream(
        request: Request,
        max_events: Annotated[int | None, Query(ge=1)] = None,
        last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    ) -> StreamingResponse:
        return StreamingResponse(
            stream_events(
                request,
                active_broker,
                heartbeat_interval=heartbeat_interval,
                max_events=max_events,
                last_event_id=last_event_id,
                on_disconnect=on_disconnect,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    return app
