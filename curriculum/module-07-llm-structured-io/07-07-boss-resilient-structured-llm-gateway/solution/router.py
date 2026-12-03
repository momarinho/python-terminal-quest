from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal, Protocol

from sanitizer import ChatMessage, ModelPricing

CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class ProviderCallError(RuntimeError):
    """Raised when an upstream LLM provider call fails."""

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


@dataclass(frozen=True)
class ProviderUsage:
    text: str
    output_tokens: int


class GatewayProvider(Protocol):
    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderUsage: ...

    def stream_tokens(self, messages: list[ChatMessage], max_output_tokens: int) -> Iterator[str]: ...


@dataclass(frozen=True)
class ProviderEndpoint:
    name: str
    client: GatewayProvider
    pricing: ModelPricing


def format_sse_event(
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


class ProviderCircuitBreaker:
    """CLOSED -> OPEN -> HALF_OPEN state machine per provider endpoint."""

    def __init__(
        self,
        *,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout_sec < 0:
            raise ValueError("recovery_timeout_sec must be >= 0")
        self.failure_threshold = failure_threshold
        self.recovery_timeout_sec = recovery_timeout_sec
        self._clock = clock
        self._state: CircuitState = "CLOSED"
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> CircuitState:
        if (
            self._state == "OPEN"
            and self._opened_at is not None
            and self._clock() - self._opened_at >= self.recovery_timeout_sec
        ):
            return "HALF_OPEN"
        return self._state

    def allow_request(self) -> bool:
        current = self.state
        if current == "OPEN":
            return False
        if current == "HALF_OPEN":
            self._state = "HALF_OPEN"
        return True

    def record_success(self) -> None:
        self._failures = 0
        self._state = "CLOSED"
        self._opened_at = None

    def record_failure(self) -> None:
        if self.state == "HALF_OPEN":
            self._state = "OPEN"
            self._opened_at = self._clock()
            return
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._state = "OPEN"
            self._opened_at = self._clock()
