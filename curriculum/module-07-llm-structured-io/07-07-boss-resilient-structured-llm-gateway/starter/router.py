from __future__ import annotations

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
    # TODO: Format id:, event:, data: lines
    raise NotImplementedError("TODO: format_sse_event")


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
        # TODO: Transition OPEN -> HALF_OPEN when recovery_timeout_sec elapses
        raise NotImplementedError("TODO: ProviderCircuitBreaker.state")

    def allow_request(self) -> bool:
        # TODO: Return False while OPEN
        raise NotImplementedError("TODO: ProviderCircuitBreaker.allow_request")

    def record_success(self) -> None:
        # TODO: Reset failures and return to CLOSED
        raise NotImplementedError("TODO: ProviderCircuitBreaker.record_success")

    def record_failure(self) -> None:
        # TODO: Handle HALF_OPEN re-open and failure_threshold -> OPEN
        raise NotImplementedError("TODO: ProviderCircuitBreaker.record_failure")
