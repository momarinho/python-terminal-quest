from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from ledger import (
    ChatMessage,
    CostLedger,
    TenantRateLimiter,
    calculate_cost_usd,
    estimate_tokens,
    scrub_pii,
)
from router import (
    CircuitOpenError,
    CircuitState,
    NoAvailableProviderError,
    ProviderCallError,
    ProviderCircuitBreaker,
    ProviderEndpoint,
    close_stream,
    format_sse_frame,
)


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused with a different payload."""


@dataclass(frozen=True)
class GatewayResponse:
    provider: str
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    fallback_used: bool
    idempotency_hit: bool
    scrubbed_messages: list[ChatMessage]


@dataclass(frozen=True)
class GatewayMetrics:
    total_requests: int
    idempotency_hits: int
    fallback_completions: int
    total_cost_usd: Decimal


@dataclass(frozen=True)
class _IdempotencyEntry:
    payload_hash: str
    response: GatewayResponse
    stored_at: float


class ResilientAiGateway:
    """End-to-end multi-provider AI gateway with scrubbing, rate limits, ledger, breakers, idempotency, and SSE."""

    def __init__(
        self,
        endpoints: Sequence[ProviderEndpoint],
        rate_limiter: TenantRateLimiter,
        cost_ledger: CostLedger,
        *,
        max_request_cost_usd: Decimal | None = None,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        idempotency_ttl_sec: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not endpoints:
            raise ValueError("At least one ProviderEndpoint is required")
        self._endpoints = list(endpoints)
        self._rate_limiter = rate_limiter
        self._cost_ledger = cost_ledger
        self._max_request_cost_usd = max_request_cost_usd
        self._idempotency_ttl_sec = idempotency_ttl_sec
        self._clock = clock
        self._breakers = {
            ep.name: ProviderCircuitBreaker(
                failure_threshold=failure_threshold,
                recovery_timeout_sec=recovery_timeout_sec,
                clock=clock,
            )
            for ep in self._endpoints
        }
        self._lock = threading.Lock()
        self._idempotency: dict[str, _IdempotencyEntry] = {}
        self._total_requests = 0
        self._idempotency_hits = 0
        self._fallback_completions = 0
        self._total_cost_usd = Decimal("0.000000")

    def breaker_state(self, provider_name: str) -> CircuitState:
        return self._breakers[provider_name].state

    def metrics(self) -> GatewayMetrics:
        """Return aggregate gateway request, idempotency, fallback, and USD metrics."""
        with self._lock:
            return GatewayMetrics(
                total_requests=self._total_requests,
                idempotency_hits=self._idempotency_hits,
                fallback_completions=self._fallback_completions,
                total_cost_usd=self._total_cost_usd,
            )

    @staticmethod
    def _scrub_messages(
        system_prompt: str,
        history: Sequence[ChatMessage],
        current_query: str,
    ) -> list[ChatMessage]:
        return [
            ChatMessage(role="system", content=scrub_pii(system_prompt)),
            *(ChatMessage(role=msg.role, content=scrub_pii(msg.content)) for msg in history),
            ChatMessage(role="user", content=scrub_pii(current_query)),
        ]

    @staticmethod
    def _payload_hash(
        tenant_id: str,
        messages: list[ChatMessage],
        max_output_tokens: int,
    ) -> str:
        raw = json.dumps(
            {
                "tenant_id": tenant_id,
                "messages": [[m.role, m.content] for m in messages],
                "max_output_tokens": max_output_tokens,
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _evict_expired_idempotency_locked(self, now: float) -> None:
        expired = [
            key
            for key, entry in self._idempotency.items()
            if (now - entry.stored_at) >= self._idempotency_ttl_sec
        ]
        for key in expired:
            del self._idempotency[key]

    def complete(
        self,
        tenant_id: str,
        system_prompt: str,
        history: Sequence[ChatMessage],
        current_query: str,
        *,
        max_output_tokens: int = 256,
        idempotency_key: str | None = None,
    ) -> GatewayResponse:
        """Scrub, check idempotency, enforce rate/USD limits, and cascade through circuit-broken endpoints."""
        if max_output_tokens < 0:
            raise ValueError("max_output_tokens must be non-negative")

        scrubbed = self._scrub_messages(system_prompt, history, current_query)
        payload_hash = self._payload_hash(tenant_id, scrubbed, max_output_tokens)

        if idempotency_key is not None:
            now = self._clock()
            with self._lock:
                self._evict_expired_idempotency_locked(now)
                cached = self._idempotency.get(idempotency_key)
                if cached is not None:
                    if cached.payload_hash != payload_hash:
                        raise IdempotencyConflictError(
                            f"Idempotency key '{idempotency_key}' reused with different payload"
                        )
                    self._total_requests += 1
                    self._idempotency_hits += 1
                    return replace(cached.response, idempotency_hit=True)

        self._rate_limiter.check_and_record(tenant_id)
        input_tokens = sum(estimate_tokens(m.content) for m in scrubbed)

        last_error: str | None = None
        for idx, ep in enumerate(self._endpoints):
            worst_case = calculate_cost_usd(input_tokens, max_output_tokens, ep.pricing)
            self._cost_ledger.check_budget(tenant_id, worst_case, self._max_request_cost_usd)
            breaker = self._breakers[ep.name]

            try:
                usage = breaker.call(
                    lambda ep=ep: ep.client.complete(
                        scrubbed,
                        max_output_tokens,
                        connect_timeout=ep.connect_timeout_sec,
                        read_timeout=ep.read_timeout_sec,
                    )
                )
            except CircuitOpenError:
                last_error = f"{ep.name}: circuit OPEN"
                continue
            except ProviderCallError as exc:
                if not exc.retryable:
                    raise
                last_error = f"{ep.name}: {exc}"
                continue

            actual_cost = calculate_cost_usd(input_tokens, usage.output_tokens, ep.pricing)
            self._cost_ledger.record_spend(tenant_id, actual_cost)
            fallback_used = idx > 0
            response = GatewayResponse(
                provider=ep.name,
                text=usage.text,
                input_tokens=input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=actual_cost,
                fallback_used=fallback_used,
                idempotency_hit=False,
                scrubbed_messages=scrubbed,
            )
            with self._lock:
                self._total_requests += 1
                if fallback_used:
                    self._fallback_completions += 1
                self._total_cost_usd += actual_cost
                if idempotency_key is not None:
                    self._idempotency[idempotency_key] = _IdempotencyEntry(
                        payload_hash=payload_hash,
                        response=response,
                        stored_at=self._clock(),
                    )
            return response

        raise NoAvailableProviderError(last_error or "All providers failed or have open circuits")

    def stream_completion(
        self,
        tenant_id: str,
        system_prompt: str,
        history: Sequence[ChatMessage],
        current_query: str,
        *,
        max_output_tokens: int = 256,
        is_disconnected: Callable[[], bool] | None = None,
    ) -> Iterator[str]:
        """Stream SSE frames with fallback, client-disconnect cancellation, and guaranteed stream cleanup."""
        if max_output_tokens < 0:
            raise ValueError("max_output_tokens must be non-negative")

        scrubbed = self._scrub_messages(system_prompt, history, current_query)
        self._rate_limiter.check_and_record(tenant_id)
        input_tokens = sum(estimate_tokens(m.content) for m in scrubbed)

        selected_ep: ProviderEndpoint | None = None
        selected_stream: Iterator[str] | None = None
        selected_idx = 0
        last_error: str | None = None

        for idx, ep in enumerate(self._endpoints):
            worst_case = calculate_cost_usd(input_tokens, max_output_tokens, ep.pricing)
            self._cost_ledger.check_budget(tenant_id, worst_case, self._max_request_cost_usd)
            breaker = self._breakers[ep.name]
            try:
                stream = breaker.call(
                    lambda ep=ep: ep.client.stream_tokens(
                        scrubbed,
                        max_output_tokens,
                        connect_timeout=ep.connect_timeout_sec,
                        read_timeout=ep.read_timeout_sec,
                    )
                )
            except CircuitOpenError:
                last_error = f"{ep.name}: circuit OPEN"
                continue
            except ProviderCallError as exc:
                if not exc.retryable:
                    raise
                last_error = f"{ep.name}: {exc}"
                continue

            selected_ep = ep
            selected_stream = stream
            selected_idx = idx
            break

        if selected_ep is None or selected_stream is None:
            raise NoAvailableProviderError(last_error or "All providers failed or have open circuits")

        def _generator() -> Iterator[str]:
            emitted_chunks: list[str] = []
            disconnected = False
            try:
                for tok_idx, token in enumerate(selected_stream):
                    if is_disconnected is not None and is_disconnected():
                        disconnected = True
                        break
                    emitted_chunks.append(token)
                    yield format_sse_frame(
                        "token",
                        {"text": token, "provider": selected_ep.name},
                        event_id=str(tok_idx),
                    )
                if not disconnected and (is_disconnected is None or not is_disconnected()):
                    yield format_sse_frame("done", "[DONE]")
            finally:
                close_stream(selected_stream)
                out_tokens = estimate_tokens("".join(emitted_chunks))
                actual_cost = calculate_cost_usd(input_tokens, out_tokens, selected_ep.pricing)
                self._cost_ledger.record_spend(tenant_id, actual_cost)
                with self._lock:
                    self._total_requests += 1
                    if selected_idx > 0:
                        self._fallback_completions += 1
                    self._total_cost_usd += actual_cost

        return _generator()
