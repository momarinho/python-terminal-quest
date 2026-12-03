from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from errors import (
    REQUEST_ID_CTX,
    ConflictError,
    NotFoundError,
    RateLimitError,
    register_problem_handlers,
)
from fastapi import Depends, FastAPI, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from middleware import install_request_context_middleware
from pydantic import BaseModel, Field, field_validator
from rate_limiter import SlidingWindowRateLimiter
from security import AuthUser, require_roles


@dataclass(frozen=True)
class AuditEvent:
    id: str
    event: str
    data: dict[str, object]


class AuditEventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[AuditEvent]] = set()
        self._seq = 0

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[AuditEvent]:
        queue: asyncio.Queue[AuditEvent] = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[AuditEvent]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, data: dict[str, object]) -> AuditEvent:
        self._seq += 1
        item = AuditEvent(id=f"aud-{self._seq}", event=event, data=data)
        for queue in list(self._subscribers):
            queue.put_nowait(item)
        return item


class PolicyCreate(BaseModel):
    policy_id: str = Field(min_length=1)
    rate_limit: int = Field(gt=0)

    @field_validator("policy_id")
    @classmethod
    def _clean_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("policy_id must not be blank")
        return cleaned


def _format_audit_sse(item: AuditEvent) -> str:
    return (
        f"id: {item.id}\n"
        f"event: {item.event}\n"
        f"data: {json.dumps(item.data)}\n\n"
    )


def create_app(
    audit_sink: list[dict[str, object]] | None = None,
    rate_limiter: SlidingWindowRateLimiter | None = None,
    audit_broker: AuditEventBroker | None = None,
    heartbeat_interval: float = 0.05,
) -> FastAPI:
    app = FastAPI(title="Hardened Admin Gateway")
    sink = audit_sink if audit_sink is not None else []
    limiter = rate_limiter if rate_limiter is not None else SlidingWindowRateLimiter()
    broker = audit_broker if audit_broker is not None else AuditEventBroker()

    register_problem_handlers(app)
    install_request_context_middleware(app, sink)
    policies: dict[str, dict[str, object]] = {}

    def enforce_rate_limit(x_client_id: Annotated[str, Header()] = "anon") -> None:
        allowed, retry_after = limiter.allow(x_client_id)
        if not allowed:
            raise RateLimitError("Rate limit exceeded", retry_after=retry_after)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/admin/policies",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(enforce_rate_limit)],
    )
    def create_policy(
        body: PolicyCreate,
        actor: Annotated[AuthUser, Depends(require_roles("admin"))],
    ) -> dict[str, object]:
        if body.policy_id in policies:
            raise ConflictError(f"Policy '{body.policy_id}' already exists")
        req_id = REQUEST_ID_CTX.get()
        record: dict[str, object] = {
            "policy_id": body.policy_id,
            "rate_limit": body.rate_limit,
            "created_by": actor.sub,
            "request_id": req_id,
        }
        policies[body.policy_id] = record
        broker.publish(
            "policy.created",
            {
                "policy_id": body.policy_id,
                "rate_limit": body.rate_limit,
                "actor": actor.sub,
                "request_id": req_id,
            },
        )
        return record

    @app.get(
        "/admin/policies/{policy_id}",
        dependencies=[Depends(enforce_rate_limit)],
    )
    def read_policy(
        policy_id: str,
        _actor: Annotated[AuthUser, Depends(require_roles("admin", "auditor"))],
    ) -> dict[str, object]:
        found = policies.get(policy_id)
        if found is None:
            raise NotFoundError(f"Policy '{policy_id}' not found")
        return found

    @app.get(
        "/admin/audit/stream",
        dependencies=[Depends(enforce_rate_limit)],
    )
    async def stream_audit_events(
        request: Request,
        _actor: Annotated[AuthUser, Depends(require_roles("admin", "auditor"))],
        max_events: Annotated[int | None, Query(ge=1)] = None,
    ) -> StreamingResponse:
        async def _event_stream() -> AsyncIterator[str]:
            queue = broker.subscribe()
            sent = 0
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        item = await asyncio.wait_for(queue.get(), timeout=heartbeat_interval)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    yield _format_audit_sse(item)
                    sent += 1
                    if max_events is not None and sent >= max_events:
                        break
            finally:
                broker.unsubscribe(queue)

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app
