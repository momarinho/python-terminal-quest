from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

JudgeVerdict = Literal["A", "B", "TIE"]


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
    """Return fraction of unique expected tools present in actual_sequence (rounded to 4 decimals); raise ValueError if expected_sequence is empty."""
    raise NotImplementedError("Implement compute_tool_accuracy")


def compute_exact_trajectory(expected_sequence: list[str], actual_sequence: list[str]) -> float:
    """Return 1.0 if actual_sequence matches expected_sequence in exact order, else 0.0."""
    raise NotImplementedError("Implement compute_exact_trajectory")


def compute_step_efficiency(optimal_steps: int, actual_steps: int) -> float:
    """Return min(1.0, optimal_steps / actual_steps) rounded to 4 decimals (0.0 if actual_steps == 0); raise ValueError if optimal_steps < 1 or actual_steps < 0."""
    raise NotImplementedError("Implement compute_step_efficiency")


def evaluate_agent_trajectories(
    cases: list[AgentCase],
    observations: list[AgentObservation],
) -> TrajectorySummary:
    """Validate case/observation alignment and aggregate tool accuracy, exact trajectory, step efficiency, and goal completion."""
    raise NotImplementedError("Implement evaluate_agent_trajectories")


def score_pairwise_debiased(
    response_a: str,
    response_b: str,
    criterion: str,
    judge: PairwiseJudge,
) -> JudgeVerdict:
    """Run forward (A, B) and swapped (B, A) judge comparisons; return winner only on agreement, else 'TIE'."""
    raise NotImplementedError("Implement score_pairwise_debiased")


def calibrate_judge_against_human(
    judge_scores: list[int],
    human_scores: list[int],
    *,
    max_mae: float = 0.5,
    min_exact_agreement: float = 0.7,
) -> CalibrationReport:
    """Compute MAE, mean bias (judge - human), exact agreement, and calibration pass/fail against human labels."""
    raise NotImplementedError("Implement calibrate_judge_against_human")
