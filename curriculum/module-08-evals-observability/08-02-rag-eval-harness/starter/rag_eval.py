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
class RagCase:
    case_id: str
    query: str
    expected_doc_ids: list[str]


@dataclass(frozen=True)
class RagObservation:
    case_id: str
    retrieved_doc_ids: list[str]
    answer_text: str
    cited_doc_ids: list[str]
    context_snippets: dict[str, str]
    latency_ms: float
    cost_usd: Decimal


class RagGatePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_recall_at_k: float = Field(ge=0.0, le=1.0)
    min_mrr_at_k: float = Field(ge=0.0, le=1.0)
    min_faithfulness: float = Field(ge=0.0, le=1.0)
    max_p95_latency_ms: float = Field(gt=0.0)
    max_total_cost_usd: Decimal = Field(gt=Decimal("0"))
    max_cost_regression_ratio: Decimal | None = Field(default=None, gt=Decimal("0"))


@dataclass(frozen=True)
class RagEvalSummary:
    total_cases: int
    mean_recall_at_k: float
    mean_mrr_at_k: float
    mean_faithfulness: float
    p95_latency_ms: float
    total_cost_usd: Decimal


@dataclass(frozen=True)
class RagEvalReport:
    passed: bool
    failed_gates: tuple[str, ...]
    summary: RagEvalSummary


def compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    """Compute Recall@K rounded to 4 decimals; raise ValueError if k < 1 or expected_ids is empty."""
    raise NotImplementedError("Implement compute_recall_at_k")


def compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    """Compute MRR@K rounded to 4 decimals; raise ValueError if k < 1 or expected_ids is empty."""
    raise NotImplementedError("Implement compute_mrr_at_k")


def compute_citation_faithfulness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    """Return 0.0 if citations are empty or missing from context_snippets; else token overlap ratio rounded to 4 decimals."""
    raise NotImplementedError("Implement compute_citation_faithfulness")


def nearest_rank_percentile(values: list[float], pct: float) -> float:
    """Return nearest-rank percentile rounded to 4 decimals; raise ValueError for empty values or pct not in (0, 100]."""
    raise NotImplementedError("Implement nearest_rank_percentile")


def evaluate_rag_suite(
    cases: list[RagCase],
    observations: list[RagObservation],
    policy: RagGatePolicy,
    *,
    k: int = 3,
    baseline_cost_usd: Decimal | None = None,
) -> RagEvalReport:
    """Align cases/observations (raising ValueError on mismatch), compute RagEvalSummary, and check CI gates.

    Failed gate keys: 'recall_at_k', 'mrr_at_k', 'faithfulness', 'p95_latency_ms',
    'max_total_cost_usd', and 'cost_regression'.
    """
    raise NotImplementedError("Implement evaluate_rag_suite")
