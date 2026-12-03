from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

_STOPWORDS = frozenset(
    {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}
)
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


@dataclass(frozen=True)
class GoldenCase:
    case_id: str
    query: str
    expected_doc_ids: list[str]
    expected_tool: str | None


@dataclass(frozen=True)
class AgentRunObservation:
    case_id: str
    retrieved_doc_ids: list[str]
    chosen_tool: str | None
    answer_text: str
    cited_doc_ids: list[str]
    context_snippets: dict[str, str]
    latency_ms: float
    cost_usd: Decimal


class EvalGatePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_recall_at_k: float = Field(ge=0.0, le=1.0)
    min_mrr_at_k: float = Field(ge=0.0, le=1.0)
    min_groundedness: float = Field(ge=0.0, le=1.0)
    min_tool_accuracy: float = Field(ge=0.0, le=1.0)
    max_p95_latency_ms: float = Field(gt=0.0)
    max_total_cost_usd: Decimal = Field(gt=Decimal("0"))
    max_cost_regression_ratio: Decimal | None = Field(default=None, gt=Decimal("0"))


@dataclass(frozen=True)
class EvalSummary:
    total_cases: int
    mean_recall_at_k: float
    mean_mrr_at_k: float
    mean_groundedness: float
    tool_accuracy: float
    p95_latency_ms: float
    total_cost_usd: Decimal


@dataclass(frozen=True)
class EvalReport:
    passed: bool
    failed_gates: tuple[str, ...]
    summary: EvalSummary


def compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    # TODO: Compute Recall@K rounded to 4 decimals; validate k >= 1 and non-empty expected_ids.
    raise NotImplementedError("TODO: compute_recall_at_k")


def compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    # TODO: Compute MRR@K rounded to 4 decimals; validate k >= 1 and non-empty expected_ids.
    raise NotImplementedError("TODO: compute_mrr_at_k")


def compute_groundedness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    # TODO: Verify cited_doc_ids exist in context_snippets and compute lexical overlap ratio.
    raise NotImplementedError("TODO: compute_groundedness")


def nearest_rank_percentile(values: list[float], pct: float) -> float:
    # TODO: Return nearest-rank percentile rounded to 4 decimals.
    raise NotImplementedError("TODO: nearest_rank_percentile")


def evaluate_suite(
    cases: list[GoldenCase],
    observations: list[AgentRunObservation],
    policy: EvalGatePolicy,
    *,
    k: int = 3,
    baseline_cost_usd: Decimal | None = None,
) -> EvalReport:
    # TODO: Align cases and observations, compute EvalSummary, and evaluate CI gate policy.
    raise NotImplementedError("TODO: evaluate_suite")
