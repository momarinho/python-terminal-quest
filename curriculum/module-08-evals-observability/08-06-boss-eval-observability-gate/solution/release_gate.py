from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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
_VALID_VERDICTS = frozenset({"A", "B", "TIE"})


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


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS}


def compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    if k < 1:
        raise ValueError("k must be >= 1")
    if not expected_ids:
        raise ValueError("expected_ids must not be empty")
    expected = set(expected_ids)
    return round(len(expected & set(retrieved_ids[:k])) / len(expected), 4)


def compute_citation_faithfulness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    if not cited_doc_ids or any(doc_id not in context_snippets for doc_id in cited_doc_ids):
        return 0.0
    answer_tokens = _tokenize(answer_text)
    if not answer_tokens:
        return 0.0
    cited_tokens = _tokenize(" ".join(context_snippets[doc_id] for doc_id in cited_doc_ids))
    return round(len(answer_tokens & cited_tokens) / len(answer_tokens), 4)


def compute_pass_at_k(num_trials: int, num_successes: int, k: int) -> float:
    if num_trials < 1 or not (0 <= num_successes <= num_trials) or not (1 <= k <= num_trials):
        raise ValueError("Invalid num_trials, num_successes, or k")
    failures = num_trials - num_successes
    if failures < k:
        return 1.0
    return round(1.0 - (math.comb(failures, k) / math.comb(num_trials, k)), 4)


def compute_pass_power_k(num_trials: int, num_successes: int, k: int) -> float:
    if num_trials < 1 or not (0 <= num_successes <= num_trials) or k < 1:
        raise ValueError("Invalid num_trials, num_successes, or k")
    return round((num_successes / num_trials) ** k, 4)


def nearest_rank_percentile(values: list[float], pct: float) -> float:
    if not values or pct <= 0.0 or pct > 100.0:
        raise ValueError("values must be non-empty and pct in (0, 100]")
    ordered = sorted(values)
    rank = max(1, math.ceil((pct / 100.0) * len(ordered)))
    return round(ordered[rank - 1], 4)


def score_pairwise_debiased(
    response_a: str,
    response_b: str,
    criterion: str,
    judge: PairwiseJudge,
) -> JudgeVerdict:
    forward = judge.compare(response_a, response_b, criterion)
    swapped = judge.compare(response_b, response_a, criterion)
    if forward not in _VALID_VERDICTS or swapped not in _VALID_VERDICTS:
        raise ValueError("Judge returned invalid verdict")
    if forward == "A" and swapped == "B":
        return "A"
    if forward == "B" and swapped == "A":
        return "B"
    return "TIE"


def _bin_counts(values: list[float], min_val: float, max_val: float, num_bins: int) -> list[int]:
    counts = [0] * num_bins
    if min_val == max_val:
        for val in values:
            counts[num_bins - 1 if val > max_val else 0] += 1
        return counts
    width = (max_val - min_val) / num_bins
    for val in values:
        idx = min(num_bins - 1, max(0, int((val - min_val) / width)))
        counts[idx] += 1
    return counts


def compute_psi(
    baseline_scores: list[float],
    current_scores: list[float],
    *,
    num_bins: int = 5,
) -> float:
    if not baseline_scores or not current_scores or num_bins < 2:
        raise ValueError("baseline_scores, current_scores must be non-empty and num_bins >= 2")
    min_val, max_val = min(baseline_scores), max(baseline_scores)
    base_counts = _bin_counts(baseline_scores, min_val, max_val, num_bins)
    curr_counts = _bin_counts(current_scores, min_val, max_val, num_bins)
    eps = 1e-6
    psi = 0.0
    for b_cnt, c_cnt in zip(base_counts, curr_counts, strict=True):
        base_p = max(b_cnt / len(baseline_scores), eps)
        curr_p = max(c_cnt / len(current_scores), eps)
        psi += (curr_p - base_p) * math.log(curr_p / base_p)
    return round(psi, 4)


def _index_trial(
    cases: list[GoldenEvalCase],
    records: list[TrialRunRecord],
) -> dict[str, TrialRunRecord]:
    if len(cases) != len(records):
        raise ValueError("Each trial run must match cases length")
    by_id = {rec.case_id: rec for rec in records}
    if len(by_id) != len(records):
        raise ValueError("Duplicate case_id in trial run")
    for case in cases:
        if case.case_id not in by_id:
            raise ValueError(f"Missing record for case_id={case.case_id!r}")
    return by_id


class ReleaseGateEvaluator:
    def __init__(self, *, clock_ms: Callable[[], float] | None = None) -> None:
        self._clock_ms = clock_ms or (lambda: time.monotonic() * 1000.0)
        self._counter = 0
        self.spans: list[SpanRecord] = []

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{self._counter}"

    @contextmanager
    def _trace(self) -> Iterator[str]:
        trace_id = self._next_id("trace")
        t_tok = _ACTIVE_TRACE_ID.set(trace_id)
        s_tok = _SPAN_STACK.set(())
        try:
            yield trace_id
        finally:
            _SPAN_STACK.reset(s_tok)
            _ACTIVE_TRACE_ID.reset(t_tok)

    @contextmanager
    def _span(self, name: str) -> Iterator[dict[str, int | Decimal]]:
        trace_id = _ACTIVE_TRACE_ID.get()
        if trace_id is None:
            raise RuntimeError("No active trace")
        stack = _SPAN_STACK.get()
        parent_id = stack[-1] if stack else None
        span_id = self._next_id("span")
        s_tok = _SPAN_STACK.set((*stack, span_id))
        usage: dict[str, int | Decimal] = {"prompt": 0, "completion": 0, "cost": Decimal("0")}
        start_ms = self._clock_ms()
        status = "OK"
        try:
            yield usage
        except Exception:
            status = "ERROR"
            raise
        finally:
            end_ms = self._clock_ms()
            _SPAN_STACK.reset(s_tok)
            self.spans.append(
                SpanRecord(
                    trace_id=trace_id,
                    span_id=span_id,
                    parent_span_id=parent_id,
                    name=name,
                    duration_ms=round(max(0.0, end_ms - start_ms), 4),
                    prompt_tokens=int(usage["prompt"]),
                    completion_tokens=int(usage["completion"]),
                    cost_usd=Decimal(str(usage["cost"])),
                    status=status,
                )
            )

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
        if not cases or not trial_runs or not baseline_input_scores:
            raise ValueError("cases, trial_runs, and baseline_input_scores must not be empty")
        if not (0.0 <= baseline_pass_rate <= 1.0):
            raise ValueError("baseline_pass_rate must be in [0.0, 1.0]")

        num_trials = len(trial_runs)
        effective_k = num_trials if trial_k is None else trial_k
        if effective_k < 1 or effective_k > num_trials:
            raise ValueError("trial_k must be in [1, len(trial_runs)]")

        indexed_trials = [_index_trial(cases, run) for run in trial_runs]
        recalls: list[float] = []
        faiths: list[float] = []
        trajectories: list[float] = []
        latencies: list[float] = []
        input_scores: list[float] = []
        judge_wins_or_ties = 0
        total_records = 0
        total_successes = 0
        success_by_case = {case.case_id: 0 for case in cases}

        with self._trace() as trace_id, self._span("release_gate"):
            for run_map in indexed_trials:
                for case in cases:
                    rec = run_map[case.case_id]
                    with self._span("eval_case") as usage:
                        usage["prompt"] = rec.prompt_tokens
                        usage["completion"] = rec.completion_tokens
                        usage["cost"] = rec.cost_usd
                        recall = compute_recall_at_k(case.expected_doc_ids, rec.retrieved_doc_ids, retrieval_k)
                        faith = compute_citation_faithfulness(
                            rec.answer_text, rec.cited_doc_ids, rec.context_snippets
                        )
                        traj = 1.0 if list(rec.actual_tool_sequence) == list(case.expected_tool_sequence) else 0.0
                        verdict = score_pairwise_debiased(
                            rec.answer_text, case.baseline_answer, criterion, judge
                        )
                        judge_ok = verdict in ("A", "TIE")

                        recalls.append(recall)
                        faiths.append(faith)
                        trajectories.append(traj)
                        latencies.append(rec.latency_ms)
                        input_scores.append(rec.input_score)
                        total_records += 1
                        if judge_ok:
                            judge_wins_or_ties += 1
                        if (
                            recall >= policy.min_recall_at_k
                            and faith >= policy.min_faithfulness
                            and traj == 1.0
                            and rec.latency_ms <= policy.max_p95_latency_ms
                            and judge_ok
                        ):
                            total_successes += 1
                            success_by_case[case.case_id] += 1

        trace_spans = [s for s in self.spans if s.trace_id == trace_id]
        total_prompt = sum(s.prompt_tokens for s in trace_spans)
        total_completion = sum(s.completion_tokens for s in trace_spans)
        total_cost = sum((s.cost_usd for s in trace_spans), Decimal("0"))

        pass_at_k_scores = [
            compute_pass_at_k(num_trials, success_by_case[c.case_id], effective_k) for c in cases
        ]
        pass_power_k_scores = [
            compute_pass_power_k(num_trials, success_by_case[c.case_id], effective_k) for c in cases
        ]
        psi = compute_psi(baseline_input_scores, input_scores)
        current_pass_rate = round(total_successes / total_records, 4)

        summary = ReleaseEvalSummary(
            total_cases=len(cases),
            trials_per_case=num_trials,
            trial_k=effective_k,
            mean_recall_at_k=round(sum(recalls) / total_records, 4),
            mean_faithfulness=round(sum(faiths) / total_records, 4),
            exact_trajectory_rate=round(sum(trajectories) / total_records, 4),
            mean_pass_at_k=round(sum(pass_at_k_scores) / len(cases), 4),
            mean_pass_power_k=round(sum(pass_power_k_scores) / len(cases), 4),
            judge_win_or_tie_rate=round(judge_wins_or_ties / total_records, 4),
            p95_latency_ms=nearest_rank_percentile(latencies, 95.0),
            psi=psi,
            current_pass_rate=current_pass_rate,
        )

        data_drifted = psi >= policy.max_psi
        concept_drifted = round(baseline_pass_rate - current_pass_rate, 4) >= policy.max_pass_rate_drop
        if data_drifted and concept_drifted:
            diagnosis = "data_and_concept_drift"
        elif concept_drifted:
            diagnosis = "concept_drift"
        elif data_drifted:
            diagnosis = "data_drift_only"
        else:
            diagnosis = "healthy"

        failed: list[str] = []
        if summary.mean_recall_at_k < policy.min_recall_at_k:
            failed.append("recall_at_k")
        if summary.mean_faithfulness < policy.min_faithfulness:
            failed.append("faithfulness")
        if summary.exact_trajectory_rate < policy.min_exact_trajectory:
            failed.append("exact_trajectory")
        if summary.mean_pass_at_k < policy.min_pass_at_k:
            failed.append("pass_at_k")
        if summary.mean_pass_power_k < policy.min_pass_power_k:
            failed.append("pass_power_k")
        if summary.judge_win_or_tie_rate < policy.min_judge_win_or_tie_rate:
            failed.append("judge_win_or_tie_rate")
        if summary.p95_latency_ms > policy.max_p95_latency_ms:
            failed.append("p95_latency_ms")
        if total_cost > policy.max_total_cost_usd:
            failed.append("max_total_cost_usd")
        if (
            baseline_cost_usd is not None
            and policy.max_cost_regression_ratio is not None
            and total_cost > baseline_cost_usd * policy.max_cost_regression_ratio
        ):
            failed.append("cost_regression")
        if data_drifted:
            failed.append("data_drift")
        if concept_drifted:
            failed.append("concept_drift")

        return ReleaseGateReport(
            approved=(len(failed) == 0),
            failed_gates=tuple(failed),
            drift_diagnosis=diagnosis,
            trace_id=trace_id,
            span_count=len(trace_spans),
            total_prompt_tokens=total_prompt,
            total_completion_tokens=total_completion,
            total_cost_usd=total_cost,
            summary=summary,
        )
