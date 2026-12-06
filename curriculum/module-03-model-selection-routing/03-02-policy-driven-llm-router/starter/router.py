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


class PolicyRouter:
    """Deterministic policy-driven router across SLM, Frontier, LRM, and VLM tiers."""

    def __init__(self, catalog: list[ModelSpec]) -> None:
        if not catalog:
            raise ValueError("catalog must not be empty")
        self._catalog = list(catalog)

    def route(self, request: RouteRequest) -> RouteDecision:
        """Select the best compliant model for the request.

        Hard rejection codes (recorded in `rejected_reasons[model.model_id]`):
          - "unsupported_modality": request.modality not in model.supported_modalities
          - "region_mismatch": request.required_region not in model.allowed_regions
          - "pii_not_allowed": request.contains_pii and not model.allows_pii
          - "latency_sla_exceeded": model.p95_latency_ms > request.max_latency_ms
          - "budget_exceeded": estimated_cost > request.max_cost_usd

        Raises PolicyViolationError if zero models pass all hard filters.

        Ranking among eligible models:
          - "simple": (estimated_cost, p95_latency_ms, -quality_score, model_id)
          - "moderate": (0 if tier in ("frontier", "vlm") else 1, estimated_cost, p95_latency_ms, -quality_score, model_id)
          - "reasoning": (0 if tier == "lrm" else 1, -quality_score, estimated_cost, p95_latency_ms, model_id)
        """
        raise NotImplementedError("Implement PolicyRouter.route")
