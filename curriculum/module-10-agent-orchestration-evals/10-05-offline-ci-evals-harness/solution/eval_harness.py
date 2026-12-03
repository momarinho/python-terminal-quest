from __future__ import annotations

import math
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


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS}


def compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    if k < 1:
        raise ValueError("k must be >= 1")
    if not expected_ids:
        raise ValueError("expected_ids must not be empty")
    expected = set(expected_ids)
    top_k = set(retrieved_ids[:k])
    return round(len(expected & top_k) / len(expected), 4)


def compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    if k < 1:
        raise ValueError("k must be >= 1")
    if not expected_ids:
        raise ValueError("expected_ids must not be empty")
    expected = set(expected_ids)
    for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in expected:
            return round(1.0 / rank, 4)
    return 0.0


def compute_groundedness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    if not cited_doc_ids:
        return 0.0
    if any(doc_id not in context_snippets for doc_id in cited_doc_ids):
        return 0.0
    answer_tokens = _tokenize(answer_text)
    if not answer_tokens:
        return 0.0
    cited_text = " ".join(context_snippets[doc_id] for doc_id in cited_doc_ids)
    cited_tokens = _tokenize(cited_text)
    return round(len(answer_tokens & cited_tokens) / len(answer_tokens), 4)


def nearest_rank_percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("values must not be empty")
    if pct <= 0.0 or pct > 100.0:
        raise ValueError("pct must be in (0, 100]")
    ordered = sorted(values)
    rank = max(1, math.ceil((pct / 100.0) * len(ordered)))
    return round(ordered[rank - 1], 4)


def evaluate_suite(
    cases: list[GoldenCase],
    observations: list[AgentRunObservation],
    policy: EvalGatePolicy,
    *,
    k: int = 3,
    baseline_cost_usd: Decimal | None = None,
) -> EvalReport:
    if not cases:
        raise ValueError("cases must not be empty")
    if len(cases) != len(observations):
        raise ValueError("cases and observations lengths must match")

    obs_by_id = {obs.case_id: obs for obs in observations}
    if len(obs_by_id) != len(observations):
        raise ValueError("Duplicate case_id in observations")

    recalls: list[float] = []
    mrrs: list[float] = []
    grounded_scores: list[float] = []
    latencies: list[float] = []
    tool_hits = 0
    total_cost = Decimal("0")

    for case in cases:
        obs = obs_by_id.get(case.case_id)
        if obs is None:
            raise ValueError(f"Missing observation for case_id={case.case_id!r}")
        recalls.append(compute_recall_at_k(case.expected_doc_ids, obs.retrieved_doc_ids, k))
        mrrs.append(compute_mrr_at_k(case.expected_doc_ids, obs.retrieved_doc_ids, k))
        grounded_scores.append(
            compute_groundedness(obs.answer_text, obs.cited_doc_ids, obs.context_snippets)
        )
        if obs.chosen_tool == case.expected_tool:
            tool_hits += 1
        latencies.append(obs.latency_ms)
        cost = Decimal(str(obs.cost_usd)) if not isinstance(obs.cost_usd, Decimal) else obs.cost_usd
        total_cost += cost

    total = len(cases)
    summary = EvalSummary(
        total_cases=total,
        mean_recall_at_k=round(sum(recalls) / total, 4),
        mean_mrr_at_k=round(sum(mrrs) / total, 4),
        mean_groundedness=round(sum(grounded_scores) / total, 4),
        tool_accuracy=round(tool_hits / total, 4),
        p95_latency_ms=nearest_rank_percentile(latencies, 95.0),
        total_cost_usd=total_cost,
    )

    failed_gates: list[str] = []
    if summary.mean_recall_at_k < policy.min_recall_at_k:
        failed_gates.append("recall_at_k")
    if summary.mean_mrr_at_k < policy.min_mrr_at_k:
        failed_gates.append("mrr_at_k")
    if summary.mean_groundedness < policy.min_groundedness:
        failed_gates.append("groundedness")
    if summary.tool_accuracy < policy.min_tool_accuracy:
        failed_gates.append("tool_accuracy")
    if summary.p95_latency_ms > policy.max_p95_latency_ms:
        failed_gates.append("p95_latency_ms")
    if summary.total_cost_usd > policy.max_total_cost_usd:
        failed_gates.append("max_total_cost_usd")
    if (
        baseline_cost_usd is not None
        and policy.max_cost_regression_ratio is not None
        and summary.total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio
    ):
        failed_gates.append("cost_regression")

    return EvalReport(
        passed=len(failed_gates) == 0,
        failed_gates=tuple(failed_gates),
        summary=summary,
    )
