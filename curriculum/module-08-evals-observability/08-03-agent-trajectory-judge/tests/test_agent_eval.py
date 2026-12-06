from typing import Literal

import pytest
from agent_eval import (
    AgentCase,
    AgentObservation,
    calibrate_judge_against_human,
    compute_exact_trajectory,
    compute_step_efficiency,
    compute_tool_accuracy,
    evaluate_agent_trajectories,
    score_pairwise_debiased,
)


class _ContentAwareJudge:
    def compare(self, response_a: str, response_b: str, criterion: str) -> Literal["A", "B", "TIE"]:
        if "cited" in response_a and "cited" not in response_b:
            return "A"
        if "cited" in response_b and "cited" not in response_a:
            return "B"
        return "TIE"


class _PositionBiasedFirstJudge:
    def compare(self, response_a: str, response_b: str, criterion: str) -> Literal["A", "B", "TIE"]:
        return "A"


def test_trajectory_and_efficiency_metrics() -> None:
    assert compute_tool_accuracy(["search", "lookup", "search"], ["lookup", "search"]) == 1.0
    assert compute_tool_accuracy(["search", "lookup"], ["search"]) == 0.5
    assert compute_exact_trajectory(["search", "lookup"], ["search", "lookup"]) == 1.0
    assert compute_exact_trajectory(["search", "lookup"], ["lookup", "search"]) == 0.0
    assert compute_step_efficiency(2, 2) == 1.0
    assert compute_step_efficiency(2, 4) == 0.5
    assert compute_step_efficiency(2, 0) == 0.0

    with pytest.raises(ValueError):
        compute_tool_accuracy([], ["search"])
    with pytest.raises(ValueError):
        compute_step_efficiency(0, 2)
    with pytest.raises(ValueError):
        compute_step_efficiency(2, -1)


def test_evaluate_agent_trajectories_aggregates_and_validates() -> None:
    cases = [
        AgentCase("c1", ["search", "ticket"], optimal_steps=2, required_goal_terms=["refund", "approved"]),
        AgentCase("c2", ["search", "billing"], optimal_steps=2, required_goal_terms=["invoice"]),
    ]
    obs = [
        AgentObservation(
            case_id="c1",
            actual_tool_sequence=["search", "ticket"],
            final_answer="Refund has been approved for customer.",
            goal_achieved=True,
        ),
        AgentObservation(
            case_id="c2",
            actual_tool_sequence=["billing", "search", "billing", "retry"],
            final_answer="Processed without target keyword.",
            goal_achieved=True,
        ),
    ]
    summary = evaluate_agent_trajectories(cases, obs)
    assert summary.total_cases == 2
    assert summary.mean_tool_accuracy == 1.0
    assert summary.exact_trajectory_rate == 0.5
    assert summary.mean_step_efficiency == 0.75
    assert summary.goal_completion_rate == 0.5

    with pytest.raises(ValueError):
        evaluate_agent_trajectories([], [])
    with pytest.raises(ValueError):
        evaluate_agent_trajectories(cases, [obs[0]])


def test_pairwise_judge_debiasing_and_calibration() -> None:
    consistent = _ContentAwareJudge()
    biased = _PositionBiasedFirstJudge()

    assert score_pairwise_debiased("Answer with cited doc", "Plain answer", "faithfulness", consistent) == "A"
    assert score_pairwise_debiased("Plain answer", "Answer with cited doc", "faithfulness", consistent) == "B"
    assert score_pairwise_debiased("Answer A", "Answer B", "faithfulness", biased) == "TIE"

    good_cal = calibrate_judge_against_human([5, 4, 3, 2, 5], [5, 4, 3, 3, 5])
    assert good_cal.sample_count == 5
    assert good_cal.mean_absolute_error == 0.2
    assert good_cal.mean_bias == -0.2
    assert good_cal.exact_agreement == 0.8
    assert good_cal.calibrated is True

    bad_cal = calibrate_judge_against_human([5, 5, 5, 5], [3, 3, 4, 2])
    assert bad_cal.calibrated is False
    assert bad_cal.mean_bias > 0.0

    with pytest.raises(ValueError):
        calibrate_judge_against_human([], [])
    with pytest.raises(ValueError):
        calibrate_judge_against_human([1, 2], [1])
