from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

_USD_QUANT = Decimal("0.000001")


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
    raise NotImplementedError("Implement estimate_tokens")


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    raise NotImplementedError("Implement scrub_pii")


def calculate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Compute exact USD cost quantized to 0.000001 (ROUND_HALF_UP)."""
    raise NotImplementedError("Implement calculate_cost_usd")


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
        raise NotImplementedError("Implement TenantRateLimiter.check_and_record")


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
        raise NotImplementedError("Implement CostLedger.spent")

    def check_budget(
        self,
        tenant_id: str,
        estimated_cost_usd: Decimal,
        max_request_cost_usd: Decimal | None = None,
    ) -> None:
        """Raise BudgetExceededError if request or cumulative tenant cap would be exceeded."""
        raise NotImplementedError("Implement CostLedger.check_budget")

    def record_spend(self, tenant_id: str, amount_usd: Decimal) -> Decimal:
        """Add amount_usd (quantized to 0.000001) to tenant_id and return new total."""
        raise NotImplementedError("Implement CostLedger.record_spend")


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
        raise NotImplementedError("Implement LlmGateway.complete")
