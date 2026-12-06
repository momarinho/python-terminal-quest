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
    """Tier-aware router optimized for cost reduction (>=60%) and p95 latency SLA."""

    _SLM_TASKS = frozenset({"classify", "extract", "faq"})

    def select_model(self, query: QueryItem) -> str:
        if query.has_image:
            return "vlm-vision"
        if query.requires_multi_step_reasoning:
            return "lrm-70b"
        if query.task_type in self._SLM_TASKS:
            return "slm-8b"
        return "frontier-32b"

    def route_batch(
        self, queries: list[QueryItem], executor: SimulatedExecutor
    ) -> list[BenchmarkOutcome]:
        return [executor.execute(self.select_model(q), q) for q in queries]
