# Offline CI Evals Harness & Cost Regression Gates

Shipping prompt changes, retrieval tweaks, or routing updates without automated offline evaluations turns users into QA testers. A CI eval harness scores deterministic golden datasets and blocks builds when quality regresses or latency/cost drifts.

## 1. Retrieval Metrics (`Recall@K`, `MRR@K`)

* `compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`:
  * Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * Return `round(len(set(expected_ids) & set(retrieved_ids[:k])) / len(set(expected_ids)), 4)`.
* `compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`:
  * Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * Scan `retrieved_ids[:k]` (1-indexed); return `round(1.0 / rank, 4)` for the first item in `expected_ids`, or `0.0` if none appear in top `k`.

## 2. Groundedness & Latency Percentiles

* `compute_groundedness(answer_text: str, cited_doc_ids: list[str], context_snippets: dict[str, str]) -> float`:
  * If `cited_doc_ids` is empty or **any** cited ID is missing from `context_snippets` (hallucinated citation), return `0.0`.
  * Tokenize lowercase alphanumeric words (`len >= 3`), excluding stopwords (`{"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}`).
  * If answer tokens are empty, return `0.0`; otherwise return `round(len(answer_tokens & cited_tokens) / len(answer_tokens), 4)`.
* `nearest_rank_percentile(values: list[float], pct: float) -> float`:
  * Raise `ValueError` if `values` is empty or `pct <= 0` or `pct > 100`.
  * Sort ascending, pick 1-based `rank = max(1, math.ceil((pct / 100.0) * len(ordered)))`, and return `round(ordered[rank - 1], 4)`.

## 3. Suite Aggregation & CI Release Gate (`evaluate_suite`)

`evaluate_suite(cases, observations, policy, *, k=3, baseline_cost_usd=None) -> EvalReport`:
* Validate non-empty `cases`, matching lengths, and identical `case_id` alignment (else raise `ValueError`).
* Compute `EvalSummary`: `total_cases`, `mean_recall_at_k`, `mean_mrr_at_k`, `mean_groundedness`, `tool_accuracy` (`chosen_tool == expected_tool`), `p95_latency_ms`, `total_cost_usd` (`Decimal`).
* Check `EvalGatePolicy` thresholds and append failure keys to `failed_gates`:
  * `"recall_at_k"`, `"mrr_at_k"`, `"groundedness"`, `"tool_accuracy"`, `"p95_latency_ms"`, `"max_total_cost_usd"`.
  * When `baseline_cost_usd is not None` and `policy.max_cost_regression_ratio is not None`, append `"cost_regression"` if `total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio`.
* Set `passed = len(failed_gates) == 0`.
