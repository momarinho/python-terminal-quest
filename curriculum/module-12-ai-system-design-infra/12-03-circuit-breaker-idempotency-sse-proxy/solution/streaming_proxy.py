from __future__ import annotations

import json
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Literal, TypeVar, cast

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

    def _refresh_state_locked(self) -> CircuitState:
        if self._state == "OPEN" and (self._clock() - self._opened_at) >= self._recovery_timeout:
            self._state = "HALF_OPEN"
            self._half_open_in_flight = 0
            self._generation += 1
        return self._state

    def _trip_open_locked(self) -> None:
        self._state = "OPEN"
        self._opened_at = self._clock()
        self._failure_count = self._failure_threshold
        self._half_open_in_flight = 0
        self._generation += 1

    @property
    def state(self) -> CircuitState:
        """Return current circuit state, transitioning OPEN -> HALF_OPEN after recovery_timeout."""
        with self._lock:
            return self._refresh_state_locked()

    def call(self, fn: Callable[[], T]) -> T:
        """Execute fn() if circuit allows; release lock during fn() execution."""
        with self._lock:
            current = self._refresh_state_locked()
            if current == "OPEN":
                raise CircuitOpenError("Circuit breaker is OPEN; fast-failing call")
            is_probe = current == "HALF_OPEN"
            call_generation = self._generation
            if is_probe:
                if self._half_open_in_flight >= self._half_open_max_calls:
                    raise CircuitOpenError("Circuit breaker HALF_OPEN probe slots exhausted")
                self._half_open_in_flight += 1

        try:
            result = fn()
        except Exception:
            with self._lock:
                if is_probe:
                    if call_generation == self._generation and self._state == "HALF_OPEN":
                        self._trip_open_locked()
                elif self._state == "CLOSED":
                    self._failure_count += 1
                    if self._failure_count >= self._failure_threshold:
                        self._trip_open_locked()
            raise

        with self._lock:
            if is_probe:
                if call_generation == self._generation and self._state == "HALF_OPEN":
                    self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                    self._state = "CLOSED"
                    self._failure_count = 0
                    self._generation += 1
            elif self._state == "CLOSED":
                self._failure_count = 0
        return result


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
        now = self._clock()
        with self._lock:
            expired = [
                k for k, v in self._entries.items() if (now - v.stored_at) >= self._ttl_seconds
            ]
            for k in expired:
                del self._entries[k]
            existing = self._entries.get(key)
            if existing is not None:
                if existing.payload_hash != payload_hash:
                    raise IdempotencyConflictError(
                        f"Idempotency key '{key}' already used with a different payload"
                    )
                return cast(T, existing.value), True

        value = fn()
        with self._lock:
            self._entries[key] = _IdempotencyEntry(
                payload_hash=payload_hash,
                value=value,
                stored_at=self._clock(),
            )
        return value, False


def format_sse_frame(
    event: str,
    data: dict[str, object] | str,
    event_id: str | None = None,
) -> str:
    """Format a single Server-Sent Events frame terminated by a blank line."""
    payload = json.dumps(data) if isinstance(data, dict) else str(data)
    data_lines = payload.splitlines() or [""]
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.extend(f"data: {line}" for line in data_lines)
    return "\n".join(lines) + "\n\n"


async def stream_sse_proxy(
    request: Request,
    token_stream: Iterator[str],
    *,
    on_disconnect: Callable[[], None] | None = None,
) -> AsyncIterator[str]:
    """Stream tokens as SSE frames, closing token_stream and calling on_disconnect on exit."""
    completed = False
    try:
        for idx, token in enumerate(token_stream):
            if await request.is_disconnected():
                break
            yield format_sse_frame("token", {"text": token}, event_id=str(idx))
        else:
            completed = True
        if completed and not await request.is_disconnected():
            yield format_sse_frame("done", "[DONE]")
    finally:
        close_fn = getattr(token_stream, "close", None)
        if callable(close_fn):
            close_fn()
        if on_disconnect is not None:
            on_disconnect()
