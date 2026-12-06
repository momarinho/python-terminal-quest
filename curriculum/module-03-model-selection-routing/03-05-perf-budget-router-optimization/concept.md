# Perf Budget: Optimizing an "Always-LRM" Router

A common anti-pattern in early AI deployments is routing every request to the largest **Large Reasoning Model (LRM)**. While that maximizes accuracy on hard reasoning tasks, it wastes budget and blows past p95 latency SLAs on routine classification, extraction, summarization, and vision tasks.

## Contract & Optimization Targets

In `optimized_router.py`, replace the naive `SmartRouter` (which sends everything to `"lrm-70b"`) with tier-aware routing across the four available backends:

- **`"vlm-vision"`**: for requests where `query.has_image` is `True`.
- **`"lrm-70b"`**: for text requests where `query.requires_multi_step_reasoning` is `True`.
- **`"slm-8b"`**: for non-image, non-reasoning requests with `query.task_type in ("classify", "extract", "faq")`.
- **`"frontier-32b"`**: for all other non-image, non-reasoning requests (such as `"summarize"` or general text synthesis).

## Verification Budgets

Your `SmartRouter.route_batch(queries, executor)` and `SmartRouter.select_model(query)` must satisfy all of the following on the benchmark suite:

1. **Cost Reduction:** `(baseline_lrm_cost - routed_cost) / baseline_lrm_cost * 100 >= 60.0`
2. **p95 Latency SLA:** `p95_latency_ms <= 900.0` (computed using `percentile_95(latencies)`)
3. **Hard-Query Accuracy:** `1.0` (100% accuracy on queries with `requires_multi_step_reasoning=True`)
4. **Overall Accuracy:** `>= 0.95`
