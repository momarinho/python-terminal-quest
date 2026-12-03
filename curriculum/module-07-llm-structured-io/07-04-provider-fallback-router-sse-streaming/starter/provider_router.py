from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class ProviderError(RuntimeError):
    """Error raised by an upstream LLM provider adapter."""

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


class AllProvidersFailedError(RuntimeError):
    """Raised when every configured LLM provider fails or has an open circuit."""


class LlmProvider(Protocol):
    def complete(self, prompt: str) -> str: ...

    def stream_tokens(self, prompt: str) -> Iterator[str]: ...


@dataclass(frozen=True)
class ProviderRoute:
    name: str
    client: LlmProvider


@dataclass(frozen=True)
class RoutedCompletion:
    provider: str
    text: str
    fallback_used: bool
    skipped_open_providers: list[str]


def format_sse_frame(
    event: str,
    data: dict[str, object] | str,
    event_id: str | None = None,
) -> str:
    """Format a single Server-Sent Events frame."""
    # TODO: Format optional id:, event:, data: (JSON for dicts), terminated with \n\n
    raise NotImplementedError("TODO: format_sse_frame")


class ProviderCircuitBreaker:
    """Per-provider CLOSED -> OPEN -> HALF_OPEN state machine."""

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
        # TODO: Return HALF_OPEN when OPEN and recovery_timeout_sec has elapsed
        raise NotImplementedError("TODO: ProviderCircuitBreaker.state")

    def allow_request(self) -> bool:
        # TODO: Return False when OPEN; allow CLOSED or HALF_OPEN probe
        raise NotImplementedError("TODO: ProviderCircuitBreaker.allow_request")

    def record_success(self) -> None:
        # TODO: Reset failures and transition to CLOSED
        raise NotImplementedError("TODO: ProviderCircuitBreaker.record_success")

    def record_failure(self) -> None:
        # TODO: Increment failures or re-open from HALF_OPEN; transition to OPEN at threshold
        raise NotImplementedError("TODO: ProviderCircuitBreaker.record_failure")


class ProviderRouter:
    """Routes completions and SSE token streams across ordered providers with circuit breaking."""

    def __init__(
        self,
        routes: Sequence[ProviderRoute],
        *,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not routes:
            raise ValueError("At least one ProviderRoute is required")
        self._routes = list(routes)
        self._breakers = {
            route.name: ProviderCircuitBreaker(
                failure_threshold=failure_threshold,
                recovery_timeout_sec=recovery_timeout_sec,
                clock=clock,
            )
            for route in self._routes
        }

    def breaker_state(self, provider_name: str) -> CircuitState:
        return self._breakers[provider_name].state

    def complete(self, prompt: str) -> RoutedCompletion:
        # TODO: Cascade across routes honoring breakers and retryable flag
        raise NotImplementedError("TODO: ProviderRouter.complete")

    def stream_sse(
        self,
        prompt: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_cancel: Callable[[str], None] | None = None,
    ) -> Iterator[str]:
        # TODO: Cascade before first token, emit token/done/error SSE frames, and close upstream in finally
        raise NotImplementedError("TODO: ProviderRouter.stream_sse")
