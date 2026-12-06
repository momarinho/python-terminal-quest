# Boss: Production AI Eval & Observability Release Gate

In production FDE delivery, no single metric is sufficient to approve a release. A candidate build might improve `Recall@K` while leaking retry token costs, pass `pass@k` while failing `pass^k` consistency, or pass frozen golden cases while live traffic exhibits Data or Concept Drift.

Your mission is to implement `ReleaseGateEvaluator` in `release_gate.py`, uniting every pillar of Module 8 into one deterministic CI/shadow release gate.

## 1. Core Metric Contracts

* **Retrieval & Faithfulness:**
  * `compute_recall_at_k(expected_ids, retrieved_ids, k)`: validate `k >= 1` and non-empty `expected_ids`; return deduplicated recall rounded to `4` decimals.
  * `compute_citation_faithfulness(answer_text, cited_doc_ids, context_snippets)`: fail closed to `0.0` if `cited_doc_ids` is empty or any cited ID is missing from `context_snippets`; otherwise use `_TOKEN_RE` (`r"[a-z0-9]{3,}"`) minus `_STOPWORDS` to return token overlap rounded to `4` decimals.
* **Stability (`pass@k` / `pass^k`) & Latency:**
  * `compute_pass_at_k(num_trials, num_successes, k)`: unbiased $1 - \binom{n-c}{k} / \binom{n}{k}$ rounded to `4` decimals (`1.0` if `n - c < k`), validating `num_trials >= 1`, `0 <= num_successes <= num_trials`, `1 <= k <= num_trials`.
  * `compute_pass_power_k(num_trials, num_successes, k)`: $(c / n)^k$ rounded to `4` decimals (`k >= 1`).
  * `nearest_rank_percentile(values, pct)`: validate non-empty `values` and `0 < pct <= 100`; return nearest-rank value rounded to `4` decimals.
* **Debiased Pairwise Judge:**
  * `score_pairwise_debiased(response_a, response_b, criterion, judge)`: run `(response_a, response_b)` and `(response_b, response_a)`; return `"A"` iff `(A, B)`, `"B"` iff `(B, A)`, else `"TIE"`.
* **Data Drift (PSI):**
  * `compute_psi(baseline_scores, current_scores, *, num_bins=5)`: equal-width baseline bins with out-of-range clamping and `1e-6` proportion smoothing, rounded to `4` decimals.

## 2. `ReleaseGateEvaluator.evaluate_release(...)`

* **Inputs:** `cases`, `trial_runs`, `policy` (`ReleaseGatePolicy`), `judge` (`PairwiseJudge`), `baseline_input_scores`, `baseline_pass_rate`, plus keyword options `retrieval_k=3`, `trial_k=None`, `baseline_cost_usd=None`, `criterion="quality"`.
* **Validation:** Raise `ValueError` if `cases`, `trial_runs`, or `baseline_input_scores` is empty, `baseline_pass_rate` is outside `[0.0, 1.0]`, `trial_k` is outside `[1, len(trial_runs)]`, or any trial run fails 1-to-1 `case_id` alignment.
* **Observability (`ContextVar`):** Wrap the run in an active trace (`_ACTIVE_TRACE_ID`, `_SPAN_STACK`), recording a root `"release_gate"` span and one child `"eval_case"` span per `(trial, case)` with `prompt_tokens`, `completion_tokens`, and `cost_usd` (`Decimal`).
* **Per-Trial Case Success:** A trial succeeds for a case iff `recall >= policy.min_recall_at_k`, `faithfulness >= policy.min_faithfulness`, `actual_tool_sequence == expected_tool_sequence`, `latency_ms <= policy.max_p95_latency_ms`, and debiased judge comparing `(obs.answer_text, case.baseline_answer)` returns `"A"` or `"TIE"`.
* **Gates & Report:** Check and append exact keys to `failed_gates`: `"recall_at_k"`, `"faithfulness"`, `"exact_trajectory"`, `"pass_at_k"`, `"pass_power_k"`, `"judge_win_or_tie_rate"`, `"p95_latency_ms"`, `"max_total_cost_usd"`, `"cost_regression"`, `"data_drift"` (`psi >= policy.max_psi`), and `"concept_drift"` (`(baseline_pass_rate - current_pass_rate) >= policy.max_pass_rate_drop`). Set `drift_diagnosis` to `"data_and_concept_drift"`, `"concept_drift"`, `"data_drift_only"`, or `"healthy"`, and `approved = len(failed_gates) == 0`.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [Semantic Conventions for GenAI Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md)
* [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)
