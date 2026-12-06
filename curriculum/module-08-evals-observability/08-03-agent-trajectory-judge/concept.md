# Agent Trajectory Evals & Calibrated LLM-as-a-Judge Scorer

An agent that guesses the right final answer after calling the wrong tools, looping redundantly, or skipping required verification is unsafe for production. Likewise, an uncalibrated LLM-as-a-Judge that favors whichever answer appears first will silently approve regressions.

## 1. Agent Trajectory & Goal Completion Contracts

* `compute_tool_accuracy(expected_sequence: list[str], actual_sequence: list[str]) -> float`
  * **Input invariant:** Raise `ValueError` if `expected_sequence` is empty.
  * **Contract:** Deduplicate `expected_sequence` into a set and return the fraction of unique expected tools present in `actual_sequence`, rounded to `4` decimal places.
* `compute_exact_trajectory(expected_sequence: list[str], actual_sequence: list[str]) -> float`
  * **Contract:** Return `1.0` if `list(actual_sequence) == list(expected_sequence)` in exact order and multiplicity, else `0.0`.
* `compute_step_efficiency(optimal_steps: int, actual_steps: int) -> float`
  * **Input invariant:** Raise `ValueError` if `optimal_steps < 1` or `actual_steps < 0`.
  * **Contract:** Return `0.0` if `actual_steps == 0`; otherwise return `round(min(1.0, optimal_steps / actual_steps), 4)` (capping efficiency at `1.0` when the agent finishes in `<= optimal_steps`).
* `evaluate_agent_trajectories(cases: list[AgentCase], observations: list[AgentObservation]) -> TrajectorySummary`
  * **Alignment invariant:** Raise `ValueError` if `cases` is empty, `len(cases) != len(observations)`, `observations` has duplicate `case_id`s, or any `case.case_id` is missing.
  * **Goal completion rule:** A case is goal-completed iff `obs.goal_achieved` is `True` **and** every term in `case.required_goal_terms` appears (case-insensitive substring check) in `obs.final_answer`.
  * **Summary:** Return `TrajectorySummary(total_cases, mean_tool_accuracy, exact_trajectory_rate, mean_step_efficiency, goal_completion_rate)`, with all rates/means rounded to `4` decimal places.

## 2. Position-Debiased Pairwise Judge & Human Calibration

* `PairwiseJudge` (`Protocol`): defines `compare(self, response_a: str, response_b: str, criterion: str) -> Literal["A", "B", "TIE"]`.
* `score_pairwise_debiased(response_a: str, response_b: str, criterion: str, judge: PairwiseJudge) -> Literal["A", "B", "TIE"]`
  * **Order-swapping contract:** Call `judge.compare(response_a, response_b, criterion)` (forward) and `judge.compare(response_b, response_a, criterion)` (swapped). Validate that each return value is in `{"A", "B", "TIE"}` (raising `ValueError` otherwise).
  * **Agreement rule:** Return `"A"` iff forward is `"A"` and swapped is `"B"`; return `"B"` iff forward is `"B"` and swapped is `"A"`; otherwise return `"TIE"` (neutralizing position bias).
* `calibrate_judge_against_human(judge_scores: list[int], human_scores: list[int], *, max_mae: float = 0.5, min_exact_agreement: float = 0.7) -> CalibrationReport`
  * **Input invariant:** Raise `ValueError` if lists are empty, differ in length, `max_mae < 0.0`, or `min_exact_agreement` is outside `[0.0, 1.0]`.
  * **Metrics:** Compute `mean_absolute_error` (`mean(|j - h|)`), `mean_bias` (`mean(j - h)`, positive = judge is more lenient than human), and `exact_agreement` (fraction where `j == h`), each rounded to `4` decimal places.
  * **Calibration gate:** `calibrated` is `True` iff `mean_absolute_error <= max_mae` and `exact_agreement >= min_exact_agreement`.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
