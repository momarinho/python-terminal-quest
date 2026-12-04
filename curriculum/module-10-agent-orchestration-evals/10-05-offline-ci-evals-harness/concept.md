# Offline CI Evals Harness: Retrieval, Trajectory, Stability & Cost Gates

Shipping prompt changes, retrieval tweaks, or routing updates without automated offline evaluations turns users into QA testers. A CI eval harness scores deterministic golden datasets across retrieval, groundedness, ordered tool trajectories, multi-trial stability, latency, and USD cost before any build ships.

## FDE Production Framing & Failure Modes

Public leaderboards suffer from saturation and a **real-world gap**—high scores on generic benchmarks rarely predict how an agent handles messy customer schemas, ACLs, and multi-step workflows. FDEs define a measurable **Definition of Done (DoD)** on domain-specific golden suites before launch:

* **Four Evaluation Axes:** Evaluate **Outcome** (Task Success), **Trajectory** (ordered tool-call sequence vs. redundant or out-of-order steps), **Tool Use** (tool selection, valid args, zero hallucinated tools), and **Planning** alongside **p95 Latency** and **USD Cost**.
* **Capability (`pass@k`) vs. Regression Stability (`pass^k`):** Even at `temperature=0`, floating-point and provider variance cause non-deterministic runs. Following Anthropic's eval methodology, distinguish **capability evals**—**`pass@k`** (probability that *at least one* of $k$ trials succeeds)—from **regression / reliability evals**—**`pass^k`** (probability that *all* $k$ trials succeed consistently). A flaky agent can score high `pass@k` while failing `pass^k` in production.
* **Observability vs. Evaluation:** Production harnesses pair `Session -> Trace -> nested Spans` telemetry (prompts, model, tokens, USD, tool I/O, retries with PII/secret masking) with an evaluation pyramid combining fast **deterministic CI assertions** (this stage), human-calibrated **LLM-as-a-Judge** for open-ended prose, and weekly **human trace audits**.

## 1. Retrieval, Groundedness & Latency Contracts

* `compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`:
  * **Input invariant:** Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * **Contract:** Deduplicate `expected_ids` and return the fraction of unique expected IDs present in `retrieved_ids[:k]`, rounded to `4` decimal places.
* `compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`:
  * **Input invariant:** Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * **Contract:** Return `round(1.0 / rank, 4)` for the 1-based rank of the earliest hit from `expected_ids` inside `retrieved_ids[:k]`, or `0.0` if none appear.
* `compute_groundedness(answer_text: str, cited_doc_ids: list[str], context_snippets: dict[str, str]) -> float`:
  * **Fail-closed citation invariant:** Return `0.0` if `cited_doc_ids` is empty or if **any** cited ID is missing from `context_snippets` (hallucinated citation).
  * **Tokenization contract:** Lowercase text and extract tokens matching `_TOKEN_RE` (`r"[a-z0-9]{3,}"`, excluding underscores and 1–2 char tokens), removing `_STOPWORDS` (`{"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}`). If answer tokens are empty, return `0.0`; otherwise return the fraction of unique answer tokens supported by the union of cited snippet tokens, rounded to `4` decimal places.
* `nearest_rank_percentile(values: list[float], pct: float) -> float`:
  * **Input invariant:** Raise `ValueError` if `values` is empty or `pct` is outside `(0, 100]`.
  * **Contract:** Using ascending sort and 1-based nearest-rank indexing (`ceil((pct / 100.0) * n)`), return the selected value rounded to `4` decimal places.

## 2. Ordered Tool Trajectory & Multi-Trial Stability (`pass@k` / `pass^k`)

* `compute_trajectory_accuracy(expected_tool_sequence: list[str], actual_tool_sequence: list[str]) -> float`:
  * **Ordered sequence invariant:** Returns `1.0` only when `actual_tool_sequence` matches `expected_tool_sequence` in exact step order (catching swapped steps, missing calls, and redundant/hallucinated tool calls), and `0.0` otherwise.
* `compute_pass_at_k(num_trials: int, num_successes: int, k: int) -> float`:
  * **Input invariant:** Raise `ValueError` unless `num_trials >= 1`, `0 <= num_successes <= num_trials`, and `1 <= k <= num_trials`.
  * **Unbiased capability contract:** Computes $1 - \binom{n - c}{k} / \binom{n}{k}$ (returning `1.0` whenever fewer than `k` failures remain), rounded to `4` decimal places.
* `compute_pass_power_k(num_trials: int, num_successes: int, k: int) -> float`:
  * **Input invariant:** Raise `ValueError` unless `num_trials >= 1`, `0 <= num_successes <= num_trials`, and `k >= 1`.
  * **Consistency contract:** Computes $(c / n)^k$, rounded to `4` decimal places.

## 3. Suite Aggregation & CI Release Gates (`evaluate_suite` & `evaluate_multi_trial_suite`)

* Models:
  * `GoldenCase(case_id, query, expected_doc_ids, expected_tool, expected_tool_sequence=[])`
  * `AgentRunObservation(case_id, retrieved_doc_ids, chosen_tool, answer_text, cited_doc_ids, context_snippets, latency_ms, cost_usd, tool_trajectory=[])`
  * `EvalGatePolicy` (`BaseModel`, `extra="forbid"`): `min_recall_at_k`, `min_mrr_at_k`, `min_groundedness`, `min_tool_accuracy`, `max_p95_latency_ms`, `max_total_cost_usd`, `max_cost_regression_ratio=None`, plus optional `min_trajectory_accuracy=0.0`, `min_pass_at_k=0.0`, `min_pass_power_k=0.0`.
* `evaluate_suite(cases, observations, policy, *, k=3, baseline_cost_usd=None) -> EvalReport`:
  * **Alignment invariant:** Require non-empty `cases`, matching lengths, unique `case_id`s, and exact `case_id` coverage (else `ValueError`).
  * Computes `EvalSummary` (`total_cases`, `mean_recall_at_k`, `mean_mrr_at_k`, `mean_groundedness`, `tool_accuracy`, `trajectory_accuracy`, `p95_latency_ms`, `total_cost_usd` in `Decimal`). When `case.expected_tool_sequence` is non-empty, trajectory checks `obs.tool_trajectory == case.expected_tool_sequence`; otherwise it falls back to `obs.chosen_tool == case.expected_tool`.
  * Emits `failed_gates` keys for breached thresholds (`"recall_at_k"`, `"mrr_at_k"`, `"groundedness"`, `"tool_accuracy"`, `"trajectory_accuracy"`, `"p95_latency_ms"`, `"max_total_cost_usd"`, and `"cost_regression"` when `baseline_cost_usd is not None` and `policy.max_cost_regression_ratio is not None` and `total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio`). `passed` is `True` iff `failed_gates` is empty.
* `evaluate_multi_trial_suite(cases, trial_runs, policy, *, retrieval_k=3, trial_k=None, baseline_cost_usd=None) -> MultiTrialReport`:
  * Evaluates `trial_runs` (a non-empty list of full-suite observation lists, validating case alignment on every trial and `1 <= trial_k <= len(trial_runs)` where `trial_k` defaults to `len(trial_runs)`).
  * A trial succeeds for a case iff its retrieval (`recall >= min_recall_at_k`, `mrr >= min_mrr_at_k`), `groundedness >= min_groundedness`, tool selection (`chosen_tool == expected_tool` when `expected_tool is not None`), ordered trajectory (if `expected_tool_sequence` is non-empty), and `latency_ms <= max_p95_latency_ms` all pass.
  * Computes `MultiTrialSummary(total_cases, trials_per_case, trial_k, mean_pass_at_k, mean_pass_power_k, total_cost_usd)` and checks `"pass_at_k"`, `"pass_power_k"`, `"max_total_cost_usd"`, and `"cost_regression"` against `policy`.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [Semantic Conventions for GenAI Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md)
* [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
