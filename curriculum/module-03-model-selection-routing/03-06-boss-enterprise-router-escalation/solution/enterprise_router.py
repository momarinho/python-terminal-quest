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


def _rank_key(
    complexity: Complexity, model: EnterpriseModelSpec, est_cost: float
) -> tuple[object, ...]:
    if complexity == "simple":
        return (est_cost, model.p95_latency_ms, -model.quality_score, model.model_id)
    if complexity == "moderate":
        tier_pref = 0 if model.tier in ("frontier", "vlm") else 1
        return (tier_pref, est_cost, model.p95_latency_ms, -model.quality_score, model.model_id)
    tier_pref = 0 if model.tier == "lrm" else 1
    return (tier_pref, -model.quality_score, est_cost, model.p95_latency_ms, model.model_id)


def _percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.95 * (len(ordered) - 1))))
    return ordered[index]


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

    def _remaining_tenant_budget(self, tenant_id: str) -> float:
        limit = self._tenant_budgets.get(tenant_id, 0.0)
        spent = self._tenant_spent.get(tenant_id, 0.0)
        return round(max(0.0, limit - spent), 6)

    def _record_metrics(
        self, tenant_id: str, tier: ModelTier, latency_ms: float, escalated: bool
    ) -> None:
        self._tenant_requests[tenant_id] = self._tenant_requests.get(tenant_id, 0) + 1
        if escalated:
            self._tenant_escalations[tenant_id] = (
                self._tenant_escalations.get(tenant_id, 0) + 1
            )
        self._tenant_latencies.setdefault(tenant_id, []).append(latency_ms)
        tier_counts = self._tenant_tiers.setdefault(tenant_id, {})
        tier_counts[tier] = tier_counts.get(tier, 0) + 1

    def route(self, request: EnterpriseRequest) -> EnterpriseRouteResult:
        """Filter by policy, rank by complexity, execute with optional SLM->LRM escalation."""
        eligible: list[tuple[EnterpriseModelSpec, float]] = []
        rejected_reasons: dict[str, list[str]] = {}

        for model in self._catalog:
            est_cost = estimate_request_cost(model, request)
            reasons: list[str] = []
            if request.modality not in model.supported_modalities:
                reasons.append("unsupported_modality")
            if request.required_region not in model.allowed_regions:
                reasons.append("region_mismatch")
            if request.contains_pii and not model.allows_pii:
                reasons.append("pii_not_allowed")
            if model.p95_latency_ms > request.max_latency_ms:
                reasons.append("latency_sla_exceeded")
            if est_cost > request.max_request_cost_usd:
                reasons.append("budget_exceeded")

            if reasons:
                rejected_reasons[model.model_id] = reasons
            else:
                eligible.append((model, est_cost))

        if not eligible:
            raise PolicyViolationError(
                f"No compliant model for request {request.request_id!r}: {rejected_reasons}"
            )

        initial_model, _ = min(
            eligible,
            key=lambda item: _rank_key(request.complexity, item[0], item[1]),
        )

        remaining = self._remaining_tenant_budget(request.tenant_id)
        if remaining <= 0.0 or remaining < initial_model.estimated_call_cost_usd:
            raise TenantBudgetExceededError(
                f"Tenant {request.tenant_id!r} remaining budget ({remaining}) is insufficient."
            )

        initial_resp = self._client.invoke(initial_model.model_id, request.prompt)
        initial_cost = compute_actual_cost(initial_model, initial_resp)
        self._tenant_spent[request.tenant_id] = (
            self._tenant_spent.get(request.tenant_id, 0.0) + initial_cost
        )

        final_model = initial_model
        answer = initial_resp.text
        escalated = False
        escalation_reason: str | None = None
        total_cost = initial_cost
        total_latency = initial_resp.latency_ms

        confidence = logprob_to_confidence(initial_resp.avg_logprob)
        if initial_model.tier == "slm" and confidence < self._confidence_threshold:
            targets = [
                m
                for m, _ in eligible
                if m.tier in ("lrm", "frontier") and m.model_id != initial_model.model_id
            ]
            if not targets:
                escalation_reason = "no_compliant_escalation_target"
            else:
                target = min(
                    targets,
                    key=lambda m: (
                        0 if m.tier == "lrm" else 1,
                        -m.quality_score,
                        m.estimated_call_cost_usd,
                        m.model_id,
                    ),
                )
                tenant_rem = self._remaining_tenant_budget(request.tenant_id)
                fits_request = (
                    initial_cost + target.estimated_call_cost_usd <= request.max_request_cost_usd
                )
                fits_tenant = target.estimated_call_cost_usd <= tenant_rem
                if not (fits_request and fits_tenant):
                    escalation_reason = "budget_capped"
                else:
                    esc_resp = self._client.invoke(target.model_id, request.prompt)
                    esc_cost = compute_actual_cost(target, esc_resp)
                    self._tenant_spent[request.tenant_id] += esc_cost
                    final_model = target
                    answer = esc_resp.text
                    escalated = True
                    escalation_reason = "low_confidence"
                    total_cost = round(initial_cost + esc_cost, 6)
                    total_latency = round(initial_resp.latency_ms + esc_resp.latency_ms, 3)

        self._record_metrics(request.tenant_id, final_model.tier, total_latency, escalated)
        return EnterpriseRouteResult(
            request_id=request.request_id,
            tenant_id=request.tenant_id,
            answer=answer,
            initial_model_id=initial_model.model_id,
            final_model_id=final_model.model_id,
            final_tier=final_model.tier,
            escalated=escalated,
            escalation_reason=escalation_reason,
            total_cost_usd=total_cost,
            total_latency_ms=total_latency,
            rejected_reasons=rejected_reasons,
        )

    def get_tenant_metrics(self, tenant_id: str) -> TenantMetrics:
        return TenantMetrics(
            total_requests=self._tenant_requests.get(tenant_id, 0),
            escalations=self._tenant_escalations.get(tenant_id, 0),
            total_cost_usd=round(self._tenant_spent.get(tenant_id, 0.0), 6),
            p95_latency_ms=_percentile_95(self._tenant_latencies.get(tenant_id, [])),
            requests_by_tier=dict(self._tenant_tiers.get(tenant_id, {})),
        )
