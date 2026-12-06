from __future__ import annotations

import re
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

_STOPWORDS = frozenset(
    {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}
)
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_ACTIVE_TRACE_ID: ContextVar[str | None] = ContextVar("boss_active_trace_id", default=None)
_SPAN_STACK: ContextVar[tuple[str, ...]] = ContextVar("boss_span_stack", default=())

JudgeVerdict = Literal["A", "B", "TIE"]


class PairwiseJudge(Protocol):
    def compare(self, response_a: str, response_b: str, criterion: str) -> JudgeVerdict: ...


@dataclass(frozen=True)
class GoldenEvalCase:
    case_id: str
    expected_doc_ids: list[str]
    expected_tool_sequence: list[str]
    optimal_steps: int
    baseline_answer: str


@dataclass(frozen=True)
class TrialRunRecord:
    case_id: str
    retrieved_doc_ids: list[str]
    actual_tool_sequence: list[str]
    answer_text: str
    cited_doc_ids: list[str]
    context_snippets: dict[str, str]
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    cost_usd: Decimal
    input_score: float


class ReleaseGatePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_recall_at_k: float = Field(ge=0.0, le=1.0)
    min_faithfulness: float = Field(ge=0.0, le=1.0)
    min_exact_trajectory: float = Field(ge=0.0, le=1.0)
    min_pass_at_k: float = Field(ge=0.0, le=1.0)
    min_pass_power_k: float = Field(ge=0.0, le=1.0)
    min_judge_win_or_tie_rate: float = Field(ge=0.0, le=1.0)
    max_p95_latency_ms: float = Field(gt=0.0)
    max_total_cost_usd: Decimal = Field(gt=Decimal("0"))
    max_cost_regression_ratio: Decimal | None = Field(default=None, gt=Decimal("0"))
    max_psi: float = Field(default=0.2, gt=0.0)
    max_pass_rate_drop: float = Field(default=0.1, gt=0.0)


@dataclass(frozen=True)
class ReleaseEvalSummary:
    total_cases: int
    trials_per_case: int
    trial_k: int
    mean_recall_at_k: float
    mean_faithfulness: float
    exact_trajectory_rate: float
    mean_pass_at_k: float
    mean_pass_power_k: float
    judge_win_or_tie_rate: float
    p95_latency_ms: float
    psi: float
    current_pass_rate: float


@dataclass(frozen=True)
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    duration_ms: float
    prompt_tokens: int
    completion_tokens: int
    cost_usd: Decimal
    status: str


@dataclass(frozen=True)
class ReleaseGateReport:
    approved: bool
    failed_gates: tuple[str, ...]
    drift_diagnosis: str
    trace_id: str
    span_count: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_cost_usd: Decimal
    summary: ReleaseEvalSummary


def compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    """Compute Recall@K rounded to 4 decimals; validate k >= 1 and non-empty expected_ids."""
    raise NotImplementedError("Implement compute_recall_at_k")


def compute_citation_faithfulness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    """Fail-closed citation faithfulness rounded to 4 decimals."""
    raise NotImplementedError("Implement compute_citation_faithfulness")


def compute_pass_at_k(num_trials: int, num_successes: int, k: int) -> float:
    """Compute unbiased pass@k rounded to 4 decimals."""
    raise NotImplementedError("Implement compute_pass_at_k")


def compute_pass_power_k(num_trials: int, num_successes: int, k: int) -> float:
    """Compute pass^k consistency rounded to 4 decimals."""
    raise NotImplementedError("Implement compute_pass_power_k")


def nearest_rank_percentile(values: list[float], pct: float) -> float:
    """Compute nearest-rank percentile rounded to 4 decimals."""
    raise NotImplementedError("Implement nearest_rank_percentile")


def score_pairwise_debiased(
    response_a: str,
    response_b: str,
    criterion: str,
    judge: PairwiseJudge,
) -> JudgeVerdict:
    """Run forward (A, B) and swapped (B, A) judge comparisons; return winner only on agreement, else 'TIE'."""
    raise NotImplementedError("Implement score_pairwise_debiased")


def compute_psi(
    baseline_scores: list[float],
    current_scores: list[float],
    *,
    num_bins: int = 5,
) -> float:
    """Compute Population Stability Index (PSI) rounded to 4 decimals."""
    raise NotImplementedError("Implement compute_psi")


class ReleaseGateEvaluator:
    def __init__(self, *, clock_ms: Callable[[], float] | None = None) -> None:
        self._clock_ms = clock_ms or (lambda: time.monotonic() * 1000.0)
        self.spans: list[SpanRecord] = []

    def evaluate_release(
        self,
        cases: list[GoldenEvalCase],
        trial_runs: list[list[TrialRunRecord]],
        policy: ReleaseGatePolicy,
        judge: PairwiseJudge,
        baseline_input_scores: list[float],
        baseline_pass_rate: float,
        *,
        retrieval_k: int = 3,
        trial_k: int | None = None,
        baseline_cost_usd: Decimal | None = None,
        criterion: str = "quality",
    ) -> ReleaseGateReport:
        """Run full multi-axis release evaluation with ContextVar trace/span telemetry and drift gating."""
        raise NotImplementedError("Implement ReleaseGateEvaluator.evaluate_release")
