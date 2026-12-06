from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Modality = Literal["text", "image"]
Complexity = Literal["simple", "moderate", "reasoning"]
ModelTier = Literal["slm", "frontier", "lrm", "vlm"]


class PolicyViolationError(Exception):
    """Raised when no model in the catalog satisfies all hard policy constraints."""


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    tier: ModelTier
    supported_modalities: tuple[Modality, ...]
    allowed_regions: tuple[str, ...]
    allows_pii: bool
    p95_latency_ms: float
    cost_per_1k_input_usd: float
    cost_per_1k_output_usd: float
    quality_score: float


@dataclass(frozen=True)
class RouteRequest:
    request_id: str
    modality: Modality
    complexity: Complexity
    contains_pii: bool
    required_region: str
    max_latency_ms: float
    max_cost_usd: float
    estimated_input_tokens: int
    estimated_output_tokens: int


@dataclass(frozen=True)
class RouteDecision:
    selected_model_id: str
    tier: ModelTier
    estimated_cost_usd: float
    estimated_latency_ms: float
    rejected_reasons: dict[str, list[str]] = field(default_factory=dict)


def estimate_request_cost(model: ModelSpec, request: RouteRequest) -> float:
    """Return estimated USD cost rounded to 6 decimal places."""
    raw = (
        (request.estimated_input_tokens / 1000.0) * model.cost_per_1k_input_usd
        + (request.estimated_output_tokens / 1000.0) * model.cost_per_1k_output_usd
    )
    return round(raw, 6)


def _rank_key(
    complexity: Complexity, model: ModelSpec, cost_usd: float
) -> tuple[object, ...]:
    if complexity == "simple":
        return (cost_usd, model.p95_latency_ms, -model.quality_score, model.model_id)
    if complexity == "moderate":
        tier_pref = 0 if model.tier in ("frontier", "vlm") else 1
        return (tier_pref, cost_usd, model.p95_latency_ms, -model.quality_score, model.model_id)
    tier_pref = 0 if model.tier == "lrm" else 1
    return (tier_pref, -model.quality_score, cost_usd, model.p95_latency_ms, model.model_id)


class PolicyRouter:
    """Deterministic policy-driven router across SLM, Frontier, LRM, and VLM tiers."""

    def __init__(self, catalog: list[ModelSpec]) -> None:
        if not catalog:
            raise ValueError("catalog must not be empty")
        self._catalog = list(catalog)

    def route(self, request: RouteRequest) -> RouteDecision:
        """Select the best compliant model for the request."""
        eligible: list[tuple[ModelSpec, float]] = []
        rejected_reasons: dict[str, list[str]] = {}

        for model in self._catalog:
            cost = estimate_request_cost(model, request)
            reasons: list[str] = []
            if request.modality not in model.supported_modalities:
                reasons.append("unsupported_modality")
            if request.required_region not in model.allowed_regions:
                reasons.append("region_mismatch")
            if request.contains_pii and not model.allows_pii:
                reasons.append("pii_not_allowed")
            if model.p95_latency_ms > request.max_latency_ms:
                reasons.append("latency_sla_exceeded")
            if cost > request.max_cost_usd:
                reasons.append("budget_exceeded")

            if reasons:
                rejected_reasons[model.model_id] = reasons
            else:
                eligible.append((model, cost))

        if not eligible:
            raise PolicyViolationError(
                f"No compliant model for request {request.request_id!r}: {rejected_reasons}"
            )

        best_model, best_cost = min(
            eligible,
            key=lambda item: _rank_key(request.complexity, item[0], item[1]),
        )
        return RouteDecision(
            selected_model_id=best_model.model_id,
            tier=best_model.tier,
            estimated_cost_usd=best_cost,
            estimated_latency_ms=best_model.p95_latency_ms,
            rejected_reasons=rejected_reasons,
        )
