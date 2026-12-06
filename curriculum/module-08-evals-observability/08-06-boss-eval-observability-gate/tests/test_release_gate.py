from decimal import Decimal
from typing import Literal

import pytest
from release_gate import (
    GoldenEvalCase,
    ReleaseGateEvaluator,
    ReleaseGatePolicy,
    TrialRunRecord,
)


class _DeterministicJudge:
    def compare(self, response_a: str, response_b: str, criterion: str) -> Literal["A", "B", "TIE"]:
        a_ok = "grounded" in response_a.lower()
        b_ok = "grounded" in response_b.lower()
        if a_ok and not b_ok:
            return "A"
        if b_ok and not a_ok:
            return "B"
        return "TIE"


def _policy() -> ReleaseGatePolicy:
    return ReleaseGatePolicy(
        min_recall_at_k=0.9,
        min_faithfulness=0.8,
        min_exact_trajectory=1.0,
        min_pass_at_k=1.0,
        min_pass_power_k=0.8,
        min_judge_win_or_tie_rate=1.0,
        max_p95_latency_ms=300.0,
        max_total_cost_usd=Decimal("0.0200"),
        max_cost_regression_ratio=Decimal("1.25"),
        max_psi=0.2,
        max_pass_rate_drop=0.1,
    )


def test_release_gate_approves_healthy_multi_trial_release() -> None:
    cases = [
        GoldenEvalCase("c1", ["d1"], ["search", "cite"], 2, "Baseline answer"),
        GoldenEvalCase("c2", ["d2"], ["search", "ticket"], 2, "Baseline ticket"),
    ]
    trial_1 = [
        TrialRunRecord(
            case_id="c1",
            retrieved_doc_ids=["d1", "d9"],
            actual_tool_sequence=["search", "cite"],
            answer_text="Grounded outbox atomic commit.",
            cited_doc_ids=["d1"],
            context_snippets={"d1": "Grounded outbox writes atomic commit."},
            latency_ms=120.0,
            prompt_tokens=100,
            completion_tokens=30,
            cost_usd=Decimal("0.0020"),
            input_score=0.25,
        ),
        TrialRunRecord(
            case_id="c2",
            retrieved_doc_ids=["d2", "d8"],
            actual_tool_sequence=["search", "ticket"],
            answer_text="Grounded ticket escalated.",
            cited_doc_ids=["d2"],
            context_snippets={"d2": "Grounded ticket escalated to billing."},
            latency_ms=160.0,
            prompt_tokens=120,
            completion_tokens=40,
            cost_usd=Decimal("0.0025"),
            input_score=0.75,
        ),
    ]
    trial_2 = [trial_1[0], trial_1[1]]

    evaluator = ReleaseGateEvaluator()
    report = evaluator.evaluate_release(
        cases,
        [trial_1, trial_2],
        _policy(),
        _DeterministicJudge(),
        baseline_input_scores=[0.2, 0.3, 0.7, 0.8],
        baseline_pass_rate=0.95,
        baseline_cost_usd=Decimal("0.0085"),
    )

    assert report.approved is True
    assert report.failed_gates == ()
    assert report.drift_diagnosis == "healthy"
    assert report.span_count == 5  # 1 root + 4 case spans
    assert report.total_prompt_tokens == 440
    assert report.total_completion_tokens == 140
    assert report.total_cost_usd == Decimal("0.0090")
    assert report.summary.mean_pass_at_k == 1.0
    assert report.summary.mean_pass_power_k == 1.0


def test_release_gate_blocks_regressions_and_diagnoses_drift() -> None:
    cases = [
        GoldenEvalCase("c1", ["d1"], ["search", "cite"], 2, "Grounded baseline answer"),
    ]
    bad_trial = [
        TrialRunRecord(
            case_id="c1",
            retrieved_doc_ids=["d9", "d8"],
            actual_tool_sequence=["cite"],
            answer_text="Hallucinated unsupported claim.",
            cited_doc_ids=["missing"],
            context_snippets={"d1": "Grounded outbox writes atomic commit."},
            latency_ms=450.0,
            prompt_tokens=300,
            completion_tokens=100,
            cost_usd=Decimal("0.0250"),
            input_score=0.99,
        ),
    ]
    evaluator = ReleaseGateEvaluator()
    report = evaluator.evaluate_release(
        cases,
        [bad_trial],
        _policy(),
        _DeterministicJudge(),
        baseline_input_scores=[0.1, 0.2, 0.3, 0.4, 0.5],
        baseline_pass_rate=0.95,
        baseline_cost_usd=Decimal("0.0100"),
    )

    assert report.approved is False
    assert report.drift_diagnosis == "data_and_concept_drift"
    assert set(report.failed_gates) == {
        "recall_at_k",
        "faithfulness",
        "exact_trajectory",
        "pass_at_k",
        "pass_power_k",
        "judge_win_or_tie_rate",
        "p95_latency_ms",
        "max_total_cost_usd",
        "cost_regression",
        "data_drift",
        "concept_drift",
    }

    with pytest.raises(ValueError):
        evaluator.evaluate_release([], [bad_trial], _policy(), _DeterministicJudge(), [0.1], 0.9)
