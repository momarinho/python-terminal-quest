from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class QueryItem:
    query_id: str
    prompt: str
    task_type: str  # e.g., "classify", "extract", "faq", "summarize", "reason"
    token_count: int
    requires_multi_step_reasoning: bool
    has_image: bool


@dataclass(frozen=True)
class BenchmarkOutcome:
    model_id: str
    tier: str
    cost_usd: float
    latency_ms: float
    accurate: bool


class SimulatedExecutor(Protocol):
    def execute(self, model_id: str, query: QueryItem) -> BenchmarkOutcome: ...


def percentile_95(values: list[float]) -> float:
    """Compute the 95th percentile using nearest-rank over sorted values."""
    if not values:
        raise ValueError("values must not be empty")
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.95 * (len(ordered) - 1))))
    return ordered[index]


class SmartRouter:
    """Tier-aware router optimized for cost reduction (>=60%) and p95 latency SLA.

    Expected routing rules:
      - has_image == True -> "vlm-vision"
      - requires_multi_step_reasoning == True -> "lrm-70b"
      - task_type in ("classify", "extract", "faq") -> "slm-8b"
      - otherwise -> "frontier-32b"
    """

    def select_model(self, query: QueryItem) -> str:
        # Naive baseline: sends every query to the largest LRM, blowing cost & p95 latency.
        return "lrm-70b"

    def route_batch(
        self, queries: list[QueryItem], executor: SimulatedExecutor
    ) -> list[BenchmarkOutcome]:
        return [executor.execute(self.select_model(q), q) for q in queries]
