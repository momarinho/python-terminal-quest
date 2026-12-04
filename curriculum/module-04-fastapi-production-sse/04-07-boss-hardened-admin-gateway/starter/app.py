from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass

from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator
from rate_limiter import SlidingWindowRateLimiter


@dataclass(frozen=True)
class AuditEvent:
    id: str
    event: str
    data: dict[str, object]


class AuditEventBroker:
    def __init__(self, max_queue_size: int = 100, history_size: int = 100) -> None:
        if max_queue_size <= 0:
            raise ValueError("max_queue_size must be > 0")
        if history_size < 0:
            raise ValueError("history_size must be >= 0")
        self._max_queue_size = max_queue_size
        self._subscribers: set[asyncio.Queue[AuditEvent]] = set()
        self._history: deque[AuditEvent] = deque(maxlen=history_size)
        self._seq = 0

    @property
    def active_subscribers(self) -> int:
        return len(self._subscribers)

    def subscribe(self, last_event_id: str | None = None) -> asyncio.Queue[AuditEvent]:
        _ = last_event_id
        raise NotImplementedError("TODO: register bounded SSE subscriber queue and replay after last_event_id")

    def unsubscribe(self, queue: asyncio.Queue[AuditEvent]) -> None:
        raise NotImplementedError("TODO: remove SSE subscriber queue")

    def publish(self, event: str, data: dict[str, object]) -> AuditEvent:
        raise NotImplementedError("TODO: record history and publish AuditEvent with bounded backpressure")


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


def create_app(
    audit_sink: list[dict[str, object]] | None = None,
    rate_limiter: SlidingWindowRateLimiter | None = None,
    audit_broker: AuditEventBroker | None = None,
    heartbeat_interval: float = 0.05,
) -> FastAPI:
    app = FastAPI(title="Hardened Admin Gateway")
    _ = audit_sink, rate_limiter, audit_broker, heartbeat_interval
    # TODO: wire RFC 9457 handlers, context middleware, rate limit, RBAC routes, and /admin/audit/stream SSE
    return app
