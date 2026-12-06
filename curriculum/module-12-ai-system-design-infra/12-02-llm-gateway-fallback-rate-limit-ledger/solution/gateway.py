from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

_USD_QUANT = Decimal("0.000001")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GOV_ID_RE = re.compile(r"\b(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{3}-\d{2}-\d{4})\b")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:sk-|AIza|ghp_)[A-Za-z0-9_-]{8,}\b")


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ModelPricing:
    input_per_1k: Decimal
    output_per_1k: Decimal


@dataclass(frozen=True)
class ProviderUsage:
    text: str
    output_tokens: int


class LlmProvider(Protocol):
    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderUsage: ...


@dataclass(frozen=True)
class ProviderRoute:
    name: str
    client: LlmProvider
    pricing: ModelPricing


@dataclass(frozen=True)
class GatewayCompletion:
    provider: str
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    fallback_used: bool
    scrubbed_messages: list[ChatMessage]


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
    """Raised when every configured provider fails with a retryable error."""


class BudgetExceededError(ValueError):
    """Raised when a request or tenant exceeds its Decimal USD budget."""


class RateLimitExceededError(RuntimeError):
    """Raised when a tenant exceeds the sliding-window request limit."""


def estimate_tokens(text: str) -> int:
    """Return 0 for empty text, otherwise math.ceil(len(text) / 4)."""
    if not text:
        return 0
    return math.ceil(len(text) / 4)


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    cleaned = _BEARER_RE.sub("Bearer [TOKEN_REDACTED]", text)
    cleaned = _API_KEY_RE.sub("[API_KEY_REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _GOV_ID_RE.sub("[GOV_ID_REDACTED]", cleaned)
    return cleaned


def calculate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Compute exact USD cost quantized to 0.000001 (ROUND_HALF_UP)."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts must be non-negative")
    total = (
        Decimal(input_tokens) * pricing.input_per_1k
        + Decimal(output_tokens) * pricing.output_per_1k
    ) / Decimal(1000)
    return total.quantize(_USD_QUANT, rounding=ROUND_HALF_UP)


class TenantRateLimiter:
    """Thread-safe per-tenant sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, tenant_id: str) -> None:
        """Evict expired timestamps and record now, or raise RateLimitExceededError."""
        now = self._clock()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._buckets[tenant_id]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                raise RateLimitExceededError(
                    f"Tenant '{tenant_id}' exceeded {self._max_requests} requests/{self._window_seconds}s"
                )
            bucket.append(now)


class CostLedger:
    """Thread-safe per-tenant cumulative Decimal USD cost ledger."""

    def __init__(self, tenant_cap_usd: Decimal) -> None:
        if tenant_cap_usd < Decimal("0"):
            raise ValueError("tenant_cap_usd must be non-negative")
        self._tenant_cap_usd = tenant_cap_usd
        self._lock = threading.Lock()
        self._spend_by_tenant: dict[str, Decimal] = defaultdict(lambda: Decimal("0.000000"))

    def spent(self, tenant_id: str) -> Decimal:
        """Return cumulative USD spent by tenant_id."""
        with self._lock:
            return self._spend_by_tenant[tenant_id]

    def check_budget(
        self,
        tenant_id: str,
        estimated_cost_usd: Decimal,
        max_request_cost_usd: Decimal | None = None,
    ) -> None:
        """Raise BudgetExceededError if request or cumulative tenant cap would be exceeded."""
        if max_request_cost_usd is not None and estimated_cost_usd > max_request_cost_usd:
            raise BudgetExceededError(
                f"Estimated cost ${estimated_cost_usd} exceeds per-request cap ${max_request_cost_usd}"
            )
        with self._lock:
            projected = self._spend_by_tenant[tenant_id] + estimated_cost_usd
            if projected > self._tenant_cap_usd:
                raise BudgetExceededError(
                    f"Tenant '{tenant_id}' projected spend ${projected} exceeds cap ${self._tenant_cap_usd}"
                )

    def record_spend(self, tenant_id: str, amount_usd: Decimal) -> Decimal:
        """Add amount_usd (quantized to 0.000001) to tenant_id and return new total."""
        if amount_usd < Decimal("0"):
            raise ValueError("amount_usd must be non-negative")
        quantized = amount_usd.quantize(_USD_QUANT, rounding=ROUND_HALF_UP)
        with self._lock:
            updated = (self._spend_by_tenant[tenant_id] + quantized).quantize(
                _USD_QUANT, rounding=ROUND_HALF_UP
            )
            self._spend_by_tenant[tenant_id] = updated
            return updated


class LlmGateway:
    """Multi-provider LLM gateway with scrubbing, rate limiting, budget checks, and fallback."""

    def __init__(
        self,
        routes: Sequence[ProviderRoute],
        rate_limiter: TenantRateLimiter,
        cost_ledger: CostLedger,
        *,
        max_request_cost_usd: Decimal | None = None,
    ) -> None:
        if not routes:
            raise ValueError("At least one ProviderRoute is required")
        self._routes = list(routes)
        self._rate_limiter = rate_limiter
        self._cost_ledger = cost_ledger
        self._max_request_cost_usd = max_request_cost_usd

    def complete(
        self,
        tenant_id: str,
        system_prompt: str,
        history: Sequence[ChatMessage],
        current_query: str,
        *,
        max_output_tokens: int = 256,
    ) -> GatewayCompletion:
        """Scrub inputs, enforce rate & USD limits, and cascade through provider routes."""
        if max_output_tokens < 0:
            raise ValueError("max_output_tokens must be non-negative")

        scrubbed_messages = [
            ChatMessage(role="system", content=scrub_pii(system_prompt)),
            *(ChatMessage(role=msg.role, content=scrub_pii(msg.content)) for msg in history),
            ChatMessage(role="user", content=scrub_pii(current_query)),
        ]
        self._rate_limiter.check_and_record(tenant_id)
        input_tokens = sum(estimate_tokens(msg.content) for msg in scrubbed_messages)

        last_error: str | None = None
        for idx, route in enumerate(self._routes):
            worst_case_cost = calculate_cost_usd(input_tokens, max_output_tokens, route.pricing)
            self._cost_ledger.check_budget(
                tenant_id, worst_case_cost, self._max_request_cost_usd
            )
            try:
                usage = route.client.complete(scrubbed_messages, max_output_tokens)
            except ProviderError as exc:
                if not exc.retryable:
                    raise
                last_error = f"{route.name}: {exc}"
                continue

            actual_cost = calculate_cost_usd(input_tokens, usage.output_tokens, route.pricing)
            self._cost_ledger.record_spend(tenant_id, actual_cost)
            return GatewayCompletion(
                provider=route.name,
                text=usage.text,
                input_tokens=input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=actual_cost,
                fallback_used=idx > 0,
                scrubbed_messages=scrubbed_messages,
            )

        raise AllProvidersFailedError(last_error or "All providers failed")
