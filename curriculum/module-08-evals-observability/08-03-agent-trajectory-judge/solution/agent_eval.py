from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

JudgeVerdict = Literal["A", "B", "TIE"]
_VALID_VERDICTS = frozenset({"A", "B", "TIE"})


@dataclass(frozen=True)
class AgentCase:
    case_id: str
    expected_tool_sequence: list[str]
    optimal_steps: int
    required_goal_terms: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AgentObservation:
    case_id: str
    actual_tool_sequence: list[str]
    final_answer: str
    goal_achieved: bool


@dataclass(frozen=True)
class TrajectorySummary:
    total_cases: int
    mean_tool_accuracy: float
    exact_trajectory_rate: float
    mean_step_efficiency: float
    goal_completion_rate: float


class PairwiseJudge(Protocol):
    def compare(self, response_a: str, response_b: str, criterion: str) -> JudgeVerdict: ...


@dataclass(frozen=True)
class CalibrationReport:
    sample_count: int
    mean_absolute_error: float
    mean_bias: float
    exact_agreement: float
    calibrated: bool


def compute_tool_accuracy(expected_sequence: list[str], actual_sequence: list[str]) -> float:
    if not expected_sequence:
        raise ValueError("expected_sequence must not be empty")
    expected_set = set(expected_sequence)
    actual_set = set(actual_sequence)
    return round(len(expected_set & actual_set) / len(expected_set), 4)


def compute_exact_trajectory(expected_sequence: list[str], actual_sequence: list[str]) -> float:
    return 1.0 if list(actual_sequence) == list(expected_sequence) else 0.0


def compute_step_efficiency(optimal_steps: int, actual_steps: int) -> float:
    if optimal_steps < 1:
        raise ValueError("optimal_steps must be >= 1")
    if actual_steps < 0:
        raise ValueError("actual_steps must be >= 0")
    if actual_steps == 0:
        return 0.0
    return round(min(1.0, optimal_steps / actual_steps), 4)


def evaluate_agent_trajectories(
    cases: list[AgentCase],
    observations: list[AgentObservation],
) -> TrajectorySummary:
    if not cases:
        raise ValueError("cases must not be empty")
    if len(cases) != len(observations):
        raise ValueError("cases and observations lengths must match")
    obs_by_id = {obs.case_id: obs for obs in observations}
    if len(obs_by_id) != len(observations):
        raise ValueError("Duplicate case_id in observations")
    for case in cases:
        if case.case_id not in obs_by_id:
            raise ValueError(f"Missing observation for case_id={case.case_id!r}")

    tool_scores: list[float] = []
    exact_scores: list[float] = []
    efficiencies: list[float] = []
    goal_hits = 0

    for case in cases:
        obs = obs_by_id[case.case_id]
        tool_scores.append(compute_tool_accuracy(case.expected_tool_sequence, obs.actual_tool_sequence))
        exact_scores.append(compute_exact_trajectory(case.expected_tool_sequence, obs.actual_tool_sequence))
        efficiencies.append(compute_step_efficiency(case.optimal_steps, len(obs.actual_tool_sequence)))
        answer_lower = obs.final_answer.lower()
        terms_ok = all(term.lower() in answer_lower for term in case.required_goal_terms)
        if obs.goal_achieved and terms_ok:
            goal_hits += 1

    total = len(cases)
    return TrajectorySummary(
        total_cases=total,
        mean_tool_accuracy=round(sum(tool_scores) / total, 4),
        exact_trajectory_rate=round(sum(exact_scores) / total, 4),
        mean_step_efficiency=round(sum(efficiencies) / total, 4),
        goal_completion_rate=round(goal_hits / total, 4),
    )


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


def calibrate_judge_against_human(
    judge_scores: list[int],
    human_scores: list[int],
    *,
    max_mae: float = 0.5,
    min_exact_agreement: float = 0.7,
) -> CalibrationReport:
    if not judge_scores or len(judge_scores) != len(human_scores):
        raise ValueError("judge_scores and human_scores must be non-empty and equal length")
    if max_mae < 0.0:
        raise ValueError("max_mae must be >= 0.0")
    if min_exact_agreement < 0.0 or min_exact_agreement > 1.0:
        raise ValueError("min_exact_agreement must be in [0.0, 1.0]")

    n = len(judge_scores)
    mae = round(sum(abs(j - h) for j, h in zip(judge_scores, human_scores, strict=True)) / n, 4)
    bias = round(sum(j - h for j, h in zip(judge_scores, human_scores, strict=True)) / n, 4)
    agreement = round(sum(1 for j, h in zip(judge_scores, human_scores, strict=True) if j == h) / n, 4)
    return CalibrationReport(
        sample_count=n,
        mean_absolute_error=mae,
        mean_bias=bias,
        exact_agreement=agreement,
        calibrated=(mae <= max_mae and agreement >= min_exact_agreement),
    )
