# AI Observability Collector (`contextvars`) & Drift Detector

Evaluation scores tell you *whether* a pipeline passed; **observability** and **drift detection** tell you *why* it slowed down, *where* retry costs leaked, and *when* live traffic diverged from your baseline.

## 1. `contextvars` Trace & Nested Span Collector

* **Context Propagation:** Use two `contextvars.ContextVar` instances (`_ACTIVE_TRACE_ID` and `_SPAN_STACK`) so nested spans automatically inherit `trace_id` and `parent_span_id` without threading IDs through every function signature, and always reset tokens in `finally` blocks.
* **`TelemetryCollector(clock_ms=time.monotonic_ns_or_ms, id_factory=None)`:**
  * `trace(trace_id: str | None = None) -> Iterator[str]`: context manager that activates `trace_id` (generating one via `id_factory` if `None`) and resets `_SPAN_STACK` to `()`, restoring both in `finally`.
  * `span(name: str, *, kind: str = "internal", attributes: dict[str, str] | None = None) -> Iterator[SpanHandle]`:
    * Raise `RuntimeError` if called outside an active `trace(...)` context.
    * Read `parent_span_id` from the top of `_SPAN_STACK` (or `None` if root), push the new `span_id`, and yield a `SpanHandle` with `record_usage(*, prompt_tokens: int, completion_tokens: int, cost_usd: Decimal)` (raising `ValueError` on negative values) and `set_attribute(key: str, value: str)`.
    * On normal exit, record `status="OK"`, `error_type=None`. On exception, record `status="ERROR"`, `error_type=type(exc).__name__`, and re-raise. Always record `duration_ms = round(max(0.0, end_ms - start_ms), 4)` and append `SpanRecord` in `finally`.
  * `summarize_trace(trace_id: str) -> TraceMetrics`: Raise `KeyError` if no spans exist for `trace_id`; otherwise aggregate `span_count`, `error_count`, `total_prompt_tokens`, `total_completion_tokens`, exact `Decimal` `total_cost_usd`, and `total_latency_ms = round(max(end_ms) - min(start_ms), 4)`.

## 2. Data Drift (PSI) & Concept Drift Diagnosis

* `detect_data_drift(baseline_scores: list[float], current_scores: list[float], *, num_bins: int = 5, psi_threshold: float = 0.2) -> DataDriftReport`
  * **Input invariant:** Raise `ValueError` if either score list is empty, `num_bins < 2`, or `psi_threshold <= 0.0`.
  * **Binning:** Partition `[min(baseline_scores), max(baseline_scores)]` into `num_bins` equal-width bins, clamping out-of-range `current_scores` to `0` or `num_bins - 1` (and placing all values in bin `0` when `min == max`, or `num_bins - 1` if `v > max`).
  * **PSI formula:** Smooth each bin proportion with `eps = 1e-6` (`max(count / n, 1e-6)`), then compute $\text{PSI} = \sum (\text{curr}_p - \text{base}_p) \cdot \ln(\text{curr}_p / \text{base}_p)$, rounded to `4` decimal places. Set `drifted = psi >= psi_threshold`.
* `detect_concept_drift(baseline_pass_rate: float, current_pass_rate: float, *, data_drifted: bool, drop_threshold: float = 0.1) -> ConceptDriftReport`
  * **Input invariant:** Raise `ValueError` if either pass rate is outside `[0.0, 1.0]` or `drop_threshold <= 0.0`.
  * **Contract:** `accuracy_drop = round(baseline_pass_rate - current_pass_rate, 4)` and `drifted = accuracy_drop >= drop_threshold`.
  * **Diagnosis strings:** `"data_and_concept_drift"` (both drifted), `"concept_drift"` (only concept drifted), `"data_drift_only"` (only data drifted), or `"healthy"` (neither drifted).

## Recommended FDE Reading

* [Semantic Conventions for GenAI Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md)
* [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)
