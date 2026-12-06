# Catastrophic Forgetting Gate & Knowledge Distillation Evaluator

Fine-tuning a model on a narrow customer domain can silently break general reasoning (**catastrophic forgetting**). Conversely, **knowledge distillation** aims to compress a frontier teacher model's capability into a smaller, faster, cheaper student SLM. Both require deterministic release gates before deployment.

## Contract Specification (`forgetting_distill_gate.py`)

Implement these two functions:

### 1. `evaluate_forgetting_gate(baseline_scores, candidate_scores, max_drop_per_benchmark=0.02, max_avg_drop=0.015) -> dict`
Compares general benchmark scores (e.g., `{"mmlu": 0.72, "gsm8k": 0.68}`) before and after fine-tuning.
- **Validation:** Raises `ValueError` if `baseline_scores` is empty or `set(baseline_scores.keys()) != set(candidate_scores.keys())`.
- **Calculations:**
  - For each benchmark `k`: `delta = round(candidate_scores[k] - baseline_scores[k], 6)` and `drop = baseline_scores[k] - candidate_scores[k]` (positive `drop` means regression; improvements have negative `drop`).
  - `avg_drop = round(sum(baseline_scores[k] - candidate_scores[k] for k in baseline_scores) / len(baseline_scores), 6)`
  - `regressed_benchmarks = sorted(k for k in baseline_scores if (baseline_scores[k] - candidate_scores[k]) > max_drop_per_benchmark)`
- **Gate Decision:**
  - If `regressed_benchmarks` is non-empty -> `passed = False`, `reason = "per_benchmark_regression"`
  - Else if `avg_drop > max_avg_drop` -> `passed = False`, `reason = "avg_regression"`
  - Else -> `passed = True`, `reason = "ok"`
- **Returns:**
  ```python
  {
      "passed": bool,
      "avg_drop": float,
      "regressed_benchmarks": list[str],
      "deltas": dict[str, float],
      "reason": str,  # "ok" | "per_benchmark_regression" | "avg_regression"
  }
  ```

### 2. `evaluate_distillation(teacher_results, student_results, min_quality_retention=0.90, min_cost_savings_ratio=0.50) -> dict`
Each list contains dicts with keys `{"id": str, "score": float, "cost_usd": float, "latency_ms": float}`.
- **Validation:** Raises `ValueError` if either list is empty, if the sets of `"id"` values do not match, or if `teacher_avg_score <= 0` or `teacher_total_cost <= 0`.
- **Calculations:**
  - Match records by `"id"`.
  - `teacher_avg_score = round(mean(teacher scores), 6)`
  - `student_avg_score = round(mean(student scores), 6)`
  - `quality_retention = round(student_avg_score / teacher_avg_score, 6)`
  - `cost_savings_ratio = round((teacher_total_cost - student_total_cost) / teacher_total_cost, 6)`
  - `speedup = round(teacher_avg_latency / student_avg_latency, 4)` (or `0.0` if `student_avg_latency <= 0`)
- **Gate Decision:**
  - Collect `rejection_reasons`:
    - Append `"quality_below_threshold"` if `quality_retention < min_quality_retention`
    - Append `"insufficient_cost_savings"` if `cost_savings_ratio < min_cost_savings_ratio`
  - `passed = len(rejection_reasons) == 0`
- **Returns:**
  ```python
  {
      "passed": bool,
      "quality_retention": float,
      "cost_savings_ratio": float,
      "speedup": float,
      "teacher_avg_score": float,
      "student_avg_score": float,
      "rejection_reasons": list[str],
  }
  ```
