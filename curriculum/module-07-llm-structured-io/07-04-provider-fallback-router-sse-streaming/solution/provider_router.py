from __future__ import annotations

import json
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
    payload = json.dumps(data) if isinstance(data, dict) else str(data)
    data_lines = payload.splitlines() or [""]
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.extend(f"data: {line}" for line in data_lines)
    return "\n".join(lines) + "\n\n"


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


def _close_stream(stream: object) -> None:
    close_fn = getattr(stream, "close", None)
    if callable(close_fn):
        close_fn()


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
        skipped_open: list[str] = []
        last_error: str | None = None

        for idx, route in enumerate(self._routes):
            breaker = self._breakers[route.name]
            if not breaker.allow_request():
                skipped_open.append(route.name)
                continue
            try:
                text = route.client.complete(prompt)
            except ProviderError as exc:
                if not exc.retryable:
                    raise
                breaker.record_failure()
                last_error = str(exc)
                continue

            breaker.record_success()
            return RoutedCompletion(
                provider=route.name,
                text=text,
                fallback_used=idx > 0,
                skipped_open_providers=skipped_open,
            )

        raise AllProvidersFailedError(
            f"All LLM providers failed or have open circuits (last_error={last_error})"
        )

    def stream_sse(
        self,
        prompt: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_cancel: Callable[[str], None] | None = None,
    ) -> Iterator[str]:
        selected_route: ProviderRoute | None = None
        selected_breaker: ProviderCircuitBreaker | None = None
        raw_stream: Iterator[str] | None = None
        first_token: str | None = None
        stream_exhausted_immediately = False
        last_error: str | None = None

        for route in self._routes:
            breaker = self._breakers[route.name]
            if not breaker.allow_request():
                continue
            candidate_stream: Iterator[str] | None = None
            try:
                candidate_stream = iter(route.client.stream_tokens(prompt))
                try:
                    first_token = next(candidate_stream)
                except StopIteration:
                    stream_exhausted_immediately = True
                selected_route = route
                selected_breaker = breaker
                raw_stream = candidate_stream
                break
            except ProviderError as exc:
                if candidate_stream is not None:
                    _close_stream(candidate_stream)
                if not exc.retryable:
                    raise
                breaker.record_failure()
                last_error = str(exc)

        if selected_route is None or selected_breaker is None or raw_stream is None:
            raise AllProvidersFailedError(
                f"All LLM providers failed or have open circuits (last_error={last_error})"
            )

        token_count = 0
        cancelled_notified = False
        try:
            if is_cancelled is not None and is_cancelled():
                cancelled_notified = True
                if on_cancel is not None:
                    on_cancel(selected_route.name)
                return

            if not stream_exhausted_immediately and first_token is not None:
                token_count += 1
                yield format_sse_frame(
                    "token",
                    {"provider": selected_route.name, "delta": first_token},
                    event_id=f"tok-{token_count}",
                )

                while True:
                    if is_cancelled is not None and is_cancelled():
                        cancelled_notified = True
                        if on_cancel is not None:
                            on_cancel(selected_route.name)
                        return
                    try:
                        token = next(raw_stream)
                    except StopIteration:
                        break
                    except ProviderError as exc:
                        selected_breaker.record_failure()
                        yield format_sse_frame(
                            "error",
                            {"provider": selected_route.name, "message": str(exc)},
                            event_id="err",
                        )
                        return
                    token_count += 1
                    yield format_sse_frame(
                        "token",
                        {"provider": selected_route.name, "delta": token},
                        event_id=f"tok-{token_count}",
                    )

            selected_breaker.record_success()
            yield format_sse_frame(
                "done",
                {"provider": selected_route.name, "tokens": token_count},
                event_id="done",
            )
        except GeneratorExit:
            if not cancelled_notified and on_cancel is not None:
                cancelled_notified = True
                on_cancel(selected_route.name)
            raise
        finally:
            _close_stream(raw_stream)
