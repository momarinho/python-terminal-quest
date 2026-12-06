from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

from ledger import (
    ChatMessage,
    CostLedger,
    TenantRateLimiter,
)
from router import (
    CircuitState,
    ProviderCircuitBreaker,
    ProviderEndpoint,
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

    def breaker_state(self, provider_name: str) -> CircuitState:
        return self._breakers[provider_name].state

    def metrics(self) -> GatewayMetrics:
        """Return aggregate gateway request, idempotency, fallback, and USD metrics."""
        raise NotImplementedError("Implement ResilientAiGateway.metrics")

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
        raise NotImplementedError("Implement ResilientAiGateway.complete")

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
        raise NotImplementedError("Implement ResilientAiGateway.stream_completion")
        yield ""  # pragma: no cover
