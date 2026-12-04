from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from router import (
    CircuitState,
    NoAvailableProviderError,
    ProviderCallError,
    ProviderCircuitBreaker,
    ProviderEndpoint,
    ProviderUsage,
    format_sse_event,
)
from sanitizer import (
    BudgetExceededError,
    ChatMessage,
    calculate_cost_usd,
    estimate_tokens,
    trim_and_scrub_messages,
)


class StructuredRepairExhaustedError(RuntimeError):
    """Raised when structured output validation fails after all allowed repair retries."""


class StructuredTriage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    severity: Literal["low", "medium", "high", "critical"]
    summary: str = Field(min_length=5)
    retryable: bool
    actions: list[str] = Field(min_length=1)


@dataclass(frozen=True)
class StructuredGatewayResponse[ModelT: BaseModel]:
    provider: str
    data: ModelT
    attempts: int
    input_tokens: int
    output_tokens: int
    total_cost_usd: Decimal
    fallback_used: bool
    scrubbed_messages: list[ChatMessage]
    cache_hit: bool = False


type _CacheKey = tuple[str, type[BaseModel], tuple[tuple[str, str], ...], int]


@dataclass(frozen=True)
class _CachedStructuredEntry:
    provider: str
    data: BaseModel
    input_tokens: int
    output_tokens: int
    stored_at: float


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_object(raw_text: str) -> str:
    """Strip markdown fences and extract the first balanced JSON object substring."""
    fenced = _FENCE_RE.search(raw_text)
    search_text = fenced.group(1) if fenced else raw_text

    start = search_text.find("{")
    if start == -1:
        raise ValueError("No JSON object found in LLM response")

    depth = 0
    in_string = False
    escaped = False
    for idx in range(start, len(search_text)):
        ch = search_text[idx]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return search_text[start : idx + 1].strip()

    raise ValueError("No complete JSON object found in LLM response")


def _close_stream(stream: object) -> None:
    close_fn = getattr(stream, "close", None)
    if callable(close_fn):
        close_fn()


class ResilientLlmGateway:
    """Resilient Structured LLM Gateway with scrubbing, repair loop, fallback, SSE, and Decimal ledger."""

    def __init__(
        self,
        endpoints: Sequence[ProviderEndpoint],
        *,
        cache_ttl_sec: float = 60.0,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not endpoints:
            raise ValueError("At least one ProviderEndpoint is required")
        if cache_ttl_sec < 0:
            raise ValueError("cache_ttl_sec must be >= 0")
        self._endpoints = list(endpoints)
        self._cache_ttl_sec = cache_ttl_sec
        self._clock = clock
        self._breakers = {
            ep.name: ProviderCircuitBreaker(
                failure_threshold=failure_threshold,
                recovery_timeout_sec=recovery_timeout_sec,
                clock=clock,
            )
            for ep in self._endpoints
        }
        self._cache: dict[_CacheKey, _CachedStructuredEntry] = {}
        self._cache_hits = 0
        self._ledger_total_usd = Decimal("0.000000")

    @property
    def ledger_total_usd(self) -> Decimal:
        return self._ledger_total_usd

    @property
    def cache_hits(self) -> int:
        return self._cache_hits

    def breaker_state(self, provider_name: str) -> CircuitState:
        return self._breakers[provider_name].state

    def _call_with_fallback(
        self,
        messages: list[ChatMessage],
        max_output_tokens: int,
    ) -> tuple[ProviderEndpoint, ProviderUsage, bool]:
        last_error: str | None = None
        for idx, ep in enumerate(self._endpoints):
            breaker = self._breakers[ep.name]
            if not breaker.allow_request():
                continue
            try:
                usage = ep.client.complete(messages, max_output_tokens)
            except ProviderCallError as exc:
                if not exc.retryable:
                    raise
                breaker.record_failure()
                last_error = str(exc)
                continue
            breaker.record_success()
            return ep, usage, idx > 0

        raise NoAvailableProviderError(
            f"All provider endpoints failed or have open circuits (last_error={last_error})"
        )

    def complete_structured[ModelT: BaseModel](
        self,
        *,
        tenant_id: str = "default",
        system_prompt: str,
        history: list[ChatMessage],
        current_query: str,
        schema: type[ModelT],
        max_input_tokens: int = 512,
        max_output_tokens: int = 256,
        max_retries: int = 2,
        max_request_cost_usd: Decimal | None = None,
    ) -> StructuredGatewayResponse[ModelT]:
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        if max_request_cost_usd is not None and max_request_cost_usd < Decimal("0"):
            raise ValueError("max_request_cost_usd must be non-negative")

        base_messages, base_input_tokens = trim_and_scrub_messages(
            system_prompt,
            history,
            current_query,
            max_input_tokens,
        )

        cache_key: _CacheKey = (
            tenant_id,
            schema,
            tuple((m.role, m.content) for m in base_messages),
            max_output_tokens,
        )
        now = self._clock()
        cached = self._cache.get(cache_key)
        if cached is not None and now - cached.stored_at < self._cache_ttl_sec:
            self._cache_hits += 1
            cached_data = cast(ModelT, cached.data.model_copy(deep=True))
            return StructuredGatewayResponse(
                provider=cached.provider,
                data=cached_data,
                attempts=0,
                input_tokens=cached.input_tokens,
                output_tokens=cached.output_tokens,
                total_cost_usd=Decimal("0.000000"),
                fallback_used=False,
                scrubbed_messages=base_messages,
                cache_hit=True,
            )

        if max_request_cost_usd is not None:
            active_eps = [ep for ep in self._endpoints if self._breakers[ep.name].state != "OPEN"]
            if active_eps and all(
                calculate_cost_usd(base_input_tokens, 0, ep.pricing) > max_request_cost_usd
                for ep in active_eps
            ):
                raise BudgetExceededError("Pre-flight prompt cost exceeds max_request_cost_usd")

        attempt_messages = list(base_messages)
        request_cost = Decimal("0.000000")
        total_input_tokens = 0
        total_output_tokens = 0
        any_fallback = False
        last_error = ""

        for attempt in range(1, max_retries + 2):
            if max_request_cost_usd is not None and request_cost >= max_request_cost_usd and attempt > 1:
                raise BudgetExceededError(
                    f"Request USD budget ${max_request_cost_usd} exhausted after ${request_cost}"
                )

            call_input_tokens = sum(estimate_tokens(m.content) for m in attempt_messages)
            ep, usage, fallback_used = self._call_with_fallback(attempt_messages, max_output_tokens)
            any_fallback = any_fallback or fallback_used

            call_cost = calculate_cost_usd(call_input_tokens, usage.output_tokens, ep.pricing)
            request_cost += call_cost
            self._ledger_total_usd += call_cost
            total_input_tokens += call_input_tokens
            total_output_tokens += usage.output_tokens

            try:
                json_text = extract_json_object(usage.text)
                parsed = schema.model_validate_json(json_text)
                self._cache[cache_key] = _CachedStructuredEntry(
                    provider=ep.name,
                    data=parsed.model_copy(deep=True),
                    input_tokens=base_input_tokens,
                    output_tokens=usage.output_tokens,
                    stored_at=self._clock(),
                )
                return StructuredGatewayResponse(
                    provider=ep.name,
                    data=parsed,
                    attempts=attempt,
                    input_tokens=total_input_tokens,
                    output_tokens=total_output_tokens,
                    total_cost_usd=request_cost,
                    fallback_used=any_fallback,
                    scrubbed_messages=base_messages,
                    cache_hit=False,
                )
            except (ValidationError, ValueError) as exc:
                last_error = str(exc)
                if attempt <= max_retries:
                    if max_request_cost_usd is not None and request_cost >= max_request_cost_usd:
                        raise BudgetExceededError(
                            f"Request USD budget ${max_request_cost_usd} exhausted during repair loop"
                        ) from exc
                    repaired_query = (
                        f"{base_messages[-1].content}\n\n"
                        f"Previous response failed schema validation:\n{last_error}\n"
                        "Return ONLY valid JSON matching the required schema."
                    )
                    attempt_messages = [*base_messages[:-1], ChatMessage(role="user", content=repaired_query)]

        raise StructuredRepairExhaustedError(
            f"Structured output failed after {max_retries + 1} attempts: {last_error}"
        )

    def stream_sse(
        self,
        *,
        system_prompt: str,
        history: list[ChatMessage],
        current_query: str,
        max_input_tokens: int = 512,
        max_output_tokens: int = 256,
        is_cancelled: Callable[[], bool] | None = None,
        on_cancel: Callable[[str], None] | None = None,
    ) -> Iterator[str]:
        scrubbed_messages, input_tokens = trim_and_scrub_messages(
            system_prompt,
            history,
            current_query,
            max_input_tokens,
        )

        selected_ep: ProviderEndpoint | None = None
        selected_breaker: ProviderCircuitBreaker | None = None
        raw_stream: Iterator[str] | None = None
        first_token: str | None = None
        stream_empty = False
        last_error: str | None = None

        for ep in self._endpoints:
            breaker = self._breakers[ep.name]
            if not breaker.allow_request():
                continue
            candidate: Iterator[str] | None = None
            try:
                candidate = iter(ep.client.stream_tokens(scrubbed_messages, max_output_tokens))
                try:
                    first_token = next(candidate)
                except StopIteration:
                    stream_empty = True
                selected_ep = ep
                selected_breaker = breaker
                raw_stream = candidate
                break
            except ProviderCallError as exc:
                if candidate is not None:
                    _close_stream(candidate)
                if not exc.retryable:
                    raise
                breaker.record_failure()
                last_error = str(exc)

        if selected_ep is None or selected_breaker is None or raw_stream is None:
            raise NoAvailableProviderError(
                f"All provider endpoints failed or have open circuits (last_error={last_error})"
            )

        token_count = 0
        cancelled_notified = False
        try:
            if is_cancelled is not None and is_cancelled():
                cancelled_notified = True
                if on_cancel is not None:
                    on_cancel(selected_ep.name)
                return

            if not stream_empty and first_token is not None:
                token_count += 1
                yield format_sse_event(
                    "token",
                    {"provider": selected_ep.name, "delta": first_token},
                    event_id=f"tok-{token_count}",
                )

                while True:
                    if is_cancelled is not None and is_cancelled():
                        cancelled_notified = True
                        if on_cancel is not None:
                            on_cancel(selected_ep.name)
                        return
                    try:
                        tok = next(raw_stream)
                    except StopIteration:
                        break
                    except ProviderCallError as exc:
                        selected_breaker.record_failure()
                        yield format_sse_event(
                            "error",
                            {"provider": selected_ep.name, "message": str(exc)},
                            event_id="err",
                        )
                        return
                    token_count += 1
                    yield format_sse_event(
                        "token",
                        {"provider": selected_ep.name, "delta": tok},
                        event_id=f"tok-{token_count}",
                    )

            selected_breaker.record_success()
            final_cost = calculate_cost_usd(input_tokens, token_count, selected_ep.pricing)
            yield format_sse_event(
                "done",
                {"provider": selected_ep.name, "tokens": token_count, "cost_usd": str(final_cost)},
                event_id="done",
            )
        except GeneratorExit:
            if not cancelled_notified and on_cancel is not None:
                cancelled_notified = True
                on_cancel(selected_ep.name)
            raise
        finally:
            self._ledger_total_usd += calculate_cost_usd(input_tokens, token_count, selected_ep.pricing)
            _close_stream(raw_stream)
