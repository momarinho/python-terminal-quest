from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal, Protocol

Modality = Literal["text", "image"]
Complexity = Literal["simple", "moderate", "reasoning"]
ModelTier = Literal["slm", "frontier", "lrm", "vlm"]


class PolicyViolationError(Exception):
    """Raised when no model in the catalog satisfies all hard policy constraints."""


class TenantBudgetExceededError(Exception):
    """Raised when a tenant's remaining budget cannot cover the initial model call."""


@dataclass(frozen=True)
class EnterpriseModelSpec:
    model_id: str
    tier: ModelTier
    supported_modalities: tuple[Modality, ...]
    allowed_regions: tuple[str, ...]
    allows_pii: bool
    p95_latency_ms: float
    cost_per_1k_input_usd: float
    cost_per_1k_output_usd: float
    estimated_call_cost_usd: float
    quality_score: float
    total_params_b: float
    active_params_b: float


@dataclass(frozen=True)
class EnterpriseRequest:
    request_id: str
    tenant_id: str
    prompt: str
    modality: Modality
    complexity: Complexity
    contains_pii: bool
    required_region: str
    max_latency_ms: float
    max_request_cost_usd: float
    estimated_input_tokens: int
    estimated_output_tokens: int


@dataclass(frozen=True)
class ModelCallResponse:
    text: str
    avg_logprob: float
    input_tokens: int
    output_tokens: int
    latency_ms: float


class EnterpriseModelClient(Protocol):
    def invoke(self, model_id: str, prompt: str) -> ModelCallResponse: ...


@dataclass(frozen=True)
class EnterpriseRouteResult:
    request_id: str
    tenant_id: str
    answer: str
    initial_model_id: str
    final_model_id: str
    final_tier: ModelTier
    escalated: bool
    escalation_reason: str | None
    total_cost_usd: float
    total_latency_ms: float
    rejected_reasons: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class TenantMetrics:
    total_requests: int
    escalations: int
    total_cost_usd: float
    p95_latency_ms: float
    requests_by_tier: dict[str, int]


def logprob_to_confidence(avg_logprob: float) -> float:
    return min(1.0, max(0.0, math.exp(avg_logprob)))


def estimate_request_cost(model: EnterpriseModelSpec, request: EnterpriseRequest) -> float:
    raw = (
        (request.estimated_input_tokens / 1000.0) * model.cost_per_1k_input_usd
        + (request.estimated_output_tokens / 1000.0) * model.cost_per_1k_output_usd
    )
    return round(raw, 6)


def compute_actual_cost(model: EnterpriseModelSpec, response: ModelCallResponse) -> float:
    raw = (
        (response.input_tokens / 1000.0) * model.cost_per_1k_input_usd
        + (response.output_tokens / 1000.0) * model.cost_per_1k_output_usd
    )
    return round(raw, 6)


class EnterpriseRouter:
    """Multi-constraint enterprise model router with SLM->LRM escalation and tenant ledger."""

    def __init__(
        self,
        catalog: list[EnterpriseModelSpec],
        client: EnterpriseModelClient,
        tenant_budgets_usd: dict[str, float],
        confidence_threshold: float = 0.75,
    ) -> None:
        if not catalog:
            raise ValueError("catalog must not be empty")
        self._catalog = list(catalog)
        self._client = client
        self._tenant_budgets = dict(tenant_budgets_usd)
        self._confidence_threshold = confidence_threshold
        self._tenant_spent: dict[str, float] = {}
        self._tenant_requests: dict[str, int] = {}
        self._tenant_escalations: dict[str, int] = {}
        self._tenant_latencies: dict[str, list[float]] = {}
        self._tenant_tiers: dict[str, dict[str, int]] = {}

    def route(self, request: EnterpriseRequest) -> EnterpriseRouteResult:
        """Filter by policy, rank by complexity, execute with optional SLM->LRM escalation."""
        raise NotImplementedError("Implement EnterpriseRouter.route")

    def get_tenant_metrics(self, tenant_id: str) -> TenantMetrics:
        """Return aggregated cost, escalation, tier counts, and p95 latency for a tenant."""
        raise NotImplementedError("Implement EnterpriseRouter.get_tenant_metrics")
