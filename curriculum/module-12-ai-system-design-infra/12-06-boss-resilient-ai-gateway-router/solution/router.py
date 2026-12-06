from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

from ledger import ChatMessage, ModelPricing

T = TypeVar("T")
CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class ProviderCallError(RuntimeError):
    """Raised when an upstream serving provider call fails."""

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        retryable: bool = True,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable
        self.status_code = status_code


class NoAvailableProviderError(RuntimeError):
    """Raised when all provider endpoints fail or have open circuits."""


class CircuitOpenError(RuntimeError):
    """Raised when calling an operation while its circuit breaker is OPEN."""


@dataclass(frozen=True)
class ProviderUsage:
    text: str
    output_tokens: int


class ServingProvider(Protocol):
    def complete(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int,
        *,
        connect_timeout: float,
        read_timeout: float,
    ) -> ProviderUsage: ...

    def stream_tokens(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int,
        *,
        connect_timeout: float,
        read_timeout: float,
    ) -> Iterator[str]: ...


@dataclass(frozen=True)
class ProviderEndpoint:
    name: str
    client: ServingProvider
    pricing: ModelPricing
    connect_timeout_sec: float = 2.0
    read_timeout_sec: float = 15.0


def format_sse_frame(
    event: str,
    data: dict[str, object] | str,
    event_id: str | None = None,
) -> str:
    """Format an SSE frame terminated by a blank line."""
    payload = json.dumps(data) if isinstance(data, dict) else str(data)
    data_lines = payload.splitlines() or [""]
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.extend(f"data: {line}" for line in data_lines)
    return "\n".join(lines) + "\n\n"


def close_stream(stream: object) -> None:
    """Close stream if it exposes a callable close() method."""
    close_fn = getattr(stream, "close", None)
    if callable(close_fn):
        close_fn()


class ProviderCircuitBreaker:
    """Thread-safe CLOSED -> OPEN -> HALF_OPEN state machine (never holds lock across I/O)."""

    def __init__(
        self,
        *,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        half_open_max_calls: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout_sec < 0:
            raise ValueError("recovery_timeout_sec must be >= 0")
        if half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be >= 1")
        self._failure_threshold = failure_threshold
        self._recovery_timeout_sec = recovery_timeout_sec
        self._half_open_max_calls = half_open_max_calls
        self._clock = clock
        self._lock = threading.Lock()
        self._state: CircuitState = "CLOSED"
        self._failures = 0
        self._opened_at = 0.0
        self._half_open_in_flight = 0
        self._generation = 0

    def _refresh_state_locked(self) -> CircuitState:
        if self._state == "OPEN" and (self._clock() - self._opened_at) >= self._recovery_timeout_sec:
            self._state = "HALF_OPEN"
            self._half_open_in_flight = 0
            self._generation += 1
        return self._state

    def _trip_open_locked(self) -> None:
        self._state = "OPEN"
        self._opened_at = self._clock()
        self._failures = self._failure_threshold
        self._half_open_in_flight = 0
        self._generation += 1

    @property
    def state(self) -> CircuitState:
        """Return current circuit state, transitioning OPEN -> HALF_OPEN after recovery_timeout_sec."""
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
                    self._failures += 1
                    if self._failures >= self._failure_threshold:
                        self._trip_open_locked()
            raise

        with self._lock:
            if is_probe:
                if call_generation == self._generation and self._state == "HALF_OPEN":
                    self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                    self._state = "CLOSED"
                    self._failures = 0
                    self._generation += 1
            elif self._state == "CLOSED":
                self._failures = 0
        return result
