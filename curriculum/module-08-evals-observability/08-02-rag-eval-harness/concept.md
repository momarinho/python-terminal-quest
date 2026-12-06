# Deterministic RAG Eval Harness: Recall@K, MRR@K & Faithfulness

Retrieval bounds generation: if the right evidence chunks never enter the top-$k$ context window, even a frontier LLM will fabricate or hedge. Before shipping any chunking, embedding, or reranking change, FDEs run a deterministic offline RAG evaluation harness over a golden dataset to catch retrieval, faithfulness, latency, and USD cost regressions in CI.

## 1. Retrieval & Latency Contracts

* `compute_recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`
  * **Input invariant:** Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * **Contract:** Deduplicate `expected_ids` into a set and return the fraction of unique expected IDs present in `retrieved_ids[:k]`, rounded to `4` decimal places.
* `compute_mrr_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float`
  * **Input invariant:** Raise `ValueError` if `k < 1` or `expected_ids` is empty.
  * **Contract:** Scan `retrieved_ids[:k]` with 1-based `rank` and return `round(1.0 / rank, 4)` for the earliest match in `expected_ids`, or `0.0` if no expected ID appears in the top $k$.
* `nearest_rank_percentile(values: list[float], pct: float) -> float`
  * **Input invariant:** Raise `ValueError` if `values` is empty or `pct` is outside `(0.0, 100.0]`.
  * **Contract:** Sort `values` ascending and select 1-based index `max(1, math.ceil((pct / 100.0) * len(ordered)))`, returning the value rounded to `4` decimal places.

## 2. Fail-Closed Citation Faithfulness

* `compute_citation_faithfulness(answer_text: str, cited_doc_ids: list[str], context_snippets: dict[str, str]) -> float`
  * **Fail-closed citation invariant:** Return `0.0` if `cited_doc_ids` is empty or if **any** ID in `cited_doc_ids` is missing from `context_snippets` (a hallucinated citation must never score above `0.0`).
  * **Tokenization contract:** Lowercase text and extract tokens matching `_TOKEN_RE` (`r"[a-z0-9]{3,}"`), excluding `_STOPWORDS` (`{"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}`).
  * **Score contract:** If the resulting unique answer token set is empty, return `0.0`; otherwise return the fraction of unique answer tokens present in the union of tokens from the cited `context_snippets`, rounded to `4` decimal places.

## 3. Suite Aggregation & Regression Gate (`evaluate_rag_suite`)

* **Models:**
  * `RagCase(case_id: str, query: str, expected_doc_ids: list[str])`
  * `RagObservation(case_id: str, retrieved_doc_ids: list[str], answer_text: str, cited_doc_ids: list[str], context_snippets: dict[str, str], latency_ms: float, cost_usd: Decimal)`
  * `RagGatePolicy` (`BaseModel`, `extra="forbid"`): `min_recall_at_k`, `min_mrr_at_k`, `min_faithfulness`, `max_p95_latency_ms`, `max_total_cost_usd` (`Decimal`), `max_cost_regression_ratio` (`Decimal | None = None`).
  * `RagEvalSummary(total_cases, mean_recall_at_k, mean_mrr_at_k, mean_faithfulness, p95_latency_ms, total_cost_usd)`
  * `RagEvalReport(passed: bool, failed_gates: tuple[str, ...], summary: RagEvalSummary)`
* `evaluate_rag_suite(cases, observations, policy, *, k=3, baseline_cost_usd=None) -> RagEvalReport`
  * **Alignment invariant:** Raise `ValueError` if `cases` is empty, `len(cases) != len(observations)`, `observations` has duplicate `case_id`s, or any `case.case_id` lacks a matching observation.
  * **Aggregation:** Compute means rounded to `4` decimal places, `p95_latency_ms` via `nearest_rank_percentile(latencies, 95.0)`, and exact `Decimal` `total_cost_usd`.
  * **Gate keys:** Append exact gate names to `failed_gates` when breached:
    * `"recall_at_k"` (`mean_recall_at_k < policy.min_recall_at_k`)
    * `"mrr_at_k"` (`mean_mrr_at_k < policy.min_mrr_at_k`)
    * `"faithfulness"` (`mean_faithfulness < policy.min_faithfulness`)
    * `"p95_latency_ms"` (`p95_latency_ms > policy.max_p95_latency_ms`)
    * `"max_total_cost_usd"` (`total_cost_usd > policy.max_total_cost_usd`)
    * `"cost_regression"` (when `baseline_cost_usd is not None` and `policy.max_cost_regression_ratio is not None` and `total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio`)
  * `passed` is `True` if and only if `failed_gates` is empty.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
