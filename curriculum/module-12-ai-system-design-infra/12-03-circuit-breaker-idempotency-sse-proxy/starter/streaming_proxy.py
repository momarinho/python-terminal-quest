from __future__ import annotations

import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Literal, TypeVar

from fastapi import Request

T = TypeVar("T")
CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class CircuitOpenError(RuntimeError):
    """Raised when calling an operation while its circuit breaker is OPEN."""


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused with a different payload hash."""


class CircuitBreaker:
    """Thread-safe CLOSED -> OPEN -> HALF_OPEN circuit breaker (never holds lock across I/O)."""

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must be >= 0")
        if half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be >= 1")
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._half_open_max_calls = half_open_max_calls
        self._clock = clock
        self._lock = threading.Lock()
        self._state: CircuitState = "CLOSED"
        self._failure_count = 0
        self._opened_at = 0.0
        self._half_open_in_flight = 0
        self._generation = 0

    @property
    def state(self) -> CircuitState:
        """Return current circuit state, transitioning OPEN -> HALF_OPEN after recovery_timeout."""
        raise NotImplementedError("Implement CircuitBreaker.state")

    def call(self, fn: Callable[[], T]) -> T:
        """Execute fn() if circuit allows; release lock during fn() execution."""
        raise NotImplementedError("Implement CircuitBreaker.call")


@dataclass(frozen=True)
class _IdempotencyEntry:
    payload_hash: str
    value: object
    stored_at: float


class IdempotencyStore:
    """Thread-safe TTL idempotency cache."""

    def __init__(
        self,
        ttl_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be > 0")
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[str, _IdempotencyEntry] = {}

    def execute(self, key: str, payload_hash: str, fn: Callable[[], T]) -> tuple[T, bool]:
        """Return (value, cache_hit); raise IdempotencyConflictError on payload mismatch."""
        raise NotImplementedError("Implement IdempotencyStore.execute")


def format_sse_frame(
    event: str,
    data: dict[str, object] | str,
    event_id: str | None = None,
) -> str:
    """Format a single Server-Sent Events frame terminated by a blank line."""
    raise NotImplementedError("Implement format_sse_frame")


async def stream_sse_proxy(
    request: Request,
    token_stream: Iterator[str],
    *,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    """Stream tokens as SSE frames, closing token_stream and calling on_disconnect on exit."""
    raise NotImplementedError("Implement stream_sse_proxy")
    yield ""  # pragma: no cover
