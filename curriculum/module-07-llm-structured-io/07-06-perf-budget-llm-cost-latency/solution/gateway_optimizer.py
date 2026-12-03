from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class BackendResponse:
    text: str
    output_tokens: int
    latency_ms: float


class TransientBackendError(RuntimeError):
    """Raised when an upstream backend fails transiently after incurring latency."""

    def __init__(self, message: str, *, latency_ms: float = 120.0) -> None:
        super().__init__(message)
        self.latency_ms = latency_ms


class BudgetExceededError(ValueError):
    """Raised when mandatory prompt components exceed max_input_tokens."""


class LlmBackend(Protocol):
    name: str
    input_per_1k: Decimal
    output_per_1k: Decimal

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> BackendResponse: ...


@dataclass(frozen=True)
class GatewayRequest:
    tenant_id: str
    system_prompt: str
    history: list[ChatMessage]
    query: str
    max_input_tokens: int
    max_output_tokens: int = 128


@dataclass(frozen=True)
class GatewayResult:
    provider: str
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_ms: float
    cache_hit: bool


@dataclass
class GatewayStats:
    total_requests: int = 0
    cache_hits: int = 0
    total_cost_usd: Decimal = Decimal("0.000000")
    latencies_ms: list[float] = field(default_factory=list)

    def p95_latency_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        ordered = sorted(self.latencies_ms)
        idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[idx]


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


def _compute_cost(input_tokens: int, output_tokens: int, backend: LlmBackend) -> Decimal:
    raw = (
        Decimal(input_tokens) * backend.input_per_1k
        + Decimal(output_tokens) * backend.output_per_1k
    ) / Decimal(1000)
    return raw.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


type _CacheKey = tuple[str, str, tuple[tuple[str, str], ...], str, int]


@dataclass(frozen=True)
class _CachedEntry:
    provider: str
    text: str
    input_tokens: int
    output_tokens: int
    stored_at: float


class _PrimaryBreaker:
    def __init__(
        self,
        failure_threshold: int,
        recovery_timeout_sec: float,
        clock: Callable[[], float],
    ) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_timeout_sec = recovery_timeout_sec
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    def allow_primary(self) -> bool:
        if self._opened_at is None:
            return True
        return self._clock() - self._opened_at >= self._recovery_timeout_sec

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        if self._opened_at is not None:
            self._opened_at = self._clock()
            return
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_at = self._clock()


class OptimizedGateway:
    """Cost- and latency-optimized gateway with history trimming, TTL cache, and breaker."""

    def __init__(
        self,
        primary: LlmBackend,
        fallback: LlmBackend,
        *,
        cache_ttl_sec: float = 60.0,
        failure_threshold: int = 2,
        recovery_timeout_sec: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        self._primary = primary
        self._fallback = fallback
        self._cache_ttl_sec = cache_ttl_sec
        self._clock = clock
        self._breaker = _PrimaryBreaker(failure_threshold, recovery_timeout_sec, clock)
        self._cache: dict[_CacheKey, _CachedEntry] = {}
        self._stats = GatewayStats()

    @property
    def stats(self) -> GatewayStats:
        return self._stats

    def _trim_messages(self, req: GatewayRequest) -> tuple[list[ChatMessage], int]:
        base_tokens = estimate_tokens(req.system_prompt) + estimate_tokens(req.query)
        if base_tokens > req.max_input_tokens:
            raise BudgetExceededError("Mandatory prompt exceeds max_input_tokens")

        remaining = req.max_input_tokens - base_tokens
        kept_reversed: list[ChatMessage] = []
        used_tokens = base_tokens
        for msg in reversed(req.history):
            cost = estimate_tokens(msg.content)
            if cost <= remaining:
                kept_reversed.append(msg)
                remaining -= cost
                used_tokens += cost

        messages = [
            ChatMessage(role="system", content=req.system_prompt),
            *reversed(kept_reversed),
            ChatMessage(role="user", content=req.query),
        ]
        return messages, used_tokens

    def handle(self, req: GatewayRequest) -> GatewayResult:
        messages, input_tokens = self._trim_messages(req)
        cache_key: _CacheKey = (
            req.tenant_id,
            req.system_prompt,
            tuple((m.role, m.content) for m in messages[1:-1]),
            req.query,
            req.max_output_tokens,
        )

        now = self._clock()
        cached = self._cache.get(cache_key)
        if cached is not None and now - cached.stored_at < self._cache_ttl_sec:
            hit_latency = 0.5
            self._stats.total_requests += 1
            self._stats.cache_hits += 1
            self._stats.latencies_ms.append(hit_latency)
            return GatewayResult(
                provider=cached.provider,
                text=cached.text,
                input_tokens=cached.input_tokens,
                output_tokens=cached.output_tokens,
                cost_usd=Decimal("0.000000"),
                latency_ms=hit_latency,
                cache_hit=True,
            )

        accumulated_latency = 0.0
        chosen_backend: LlmBackend | None = None
        response: BackendResponse | None = None

        if self._breaker.allow_primary():
            try:
                response = self._primary.complete(messages, req.max_output_tokens)
                chosen_backend = self._primary
                accumulated_latency += response.latency_ms
                self._breaker.record_success()
            except TransientBackendError as exc:
                accumulated_latency += exc.latency_ms
                self._breaker.record_failure()

        if response is None or chosen_backend is None:
            response = self._fallback.complete(messages, req.max_output_tokens)
            chosen_backend = self._fallback
            accumulated_latency += response.latency_ms

        cost = _compute_cost(input_tokens, response.output_tokens, chosen_backend)
        self._cache[cache_key] = _CachedEntry(
            provider=chosen_backend.name,
            text=response.text,
            input_tokens=input_tokens,
            output_tokens=response.output_tokens,
            stored_at=now,
        )
        self._stats.total_requests += 1
        self._stats.total_cost_usd += cost
        self._stats.latencies_ms.append(accumulated_latency)

        return GatewayResult(
            provider=chosen_backend.name,
            text=response.text,
            input_tokens=input_tokens,
            output_tokens=response.output_tokens,
            cost_usd=cost,
            latency_ms=accumulated_latency,
            cache_hit=False,
        )
