from __future__ import annotations

from typing import Any


def evaluate_forgetting_gate(
    baseline_scores: dict[str, float],
    candidate_scores: dict[str, float],
    max_drop_per_benchmark: float = 0.02,
    max_avg_drop: float = 0.015,
) -> dict[str, Any]:
    """Evaluate post-finetuning general benchmarks for catastrophic forgetting."""
    if not baseline_scores or set(baseline_scores.keys()) != set(candidate_scores.keys()):
        raise ValueError("baseline_scores and candidate_scores must be non-empty with identical keys")

    deltas: dict[str, float] = {}
    drops: list[float] = []
    regressed_benchmarks: list[str] = []

    for bench in sorted(baseline_scores.keys()):
        base = float(baseline_scores[bench])
        cand = float(candidate_scores[bench])
        deltas[bench] = round(cand - base, 6)
        drop = base - cand
        drops.append(drop)
        if drop > max_drop_per_benchmark:
            regressed_benchmarks.append(bench)

    avg_drop = round(sum(drops) / len(drops), 6)
    if regressed_benchmarks:
        passed = False
        reason = "per_benchmark_regression"
    elif avg_drop > max_avg_drop:
        passed = False
        reason = "avg_regression"
    else:
        passed = True
        reason = "ok"

    return {
        "passed": passed,
        "avg_drop": avg_drop,
        "regressed_benchmarks": regressed_benchmarks,
        "deltas": deltas,
        "reason": reason,
    }


def evaluate_distillation(
    teacher_results: list[dict[str, Any]],
    student_results: list[dict[str, Any]],
    min_quality_retention: float = 0.90,
    min_cost_savings_ratio: float = 0.50,
) -> dict[str, Any]:
    """Compare distilled student SLM vs teacher frontier model on quality, cost, and speed."""
    if not teacher_results or not student_results:
        raise ValueError("teacher_results and student_results must be non-empty")

    teacher_by_id = {str(item["id"]): item for item in teacher_results}
    student_by_id = {str(item["id"]): item for item in student_results}
    if len(teacher_by_id) != len(teacher_results) or set(teacher_by_id) != set(student_by_id):
        raise ValueError("teacher_results and student_results must share identical unique IDs")

    n = len(teacher_by_id)
    teacher_avg_score_raw = sum(float(item["score"]) for item in teacher_by_id.values()) / n
    student_avg_score_raw = sum(float(item["score"]) for item in student_by_id.values()) / n
    teacher_total_cost = sum(float(item["cost_usd"]) for item in teacher_by_id.values())
    student_total_cost = sum(float(item["cost_usd"]) for item in student_by_id.values())

    if teacher_avg_score_raw <= 0 or teacher_total_cost <= 0:
        raise ValueError("teacher_avg_score and teacher_total_cost must be positive")

    teacher_avg_latency = sum(float(item["latency_ms"]) for item in teacher_by_id.values()) / n
    student_avg_latency = sum(float(item["latency_ms"]) for item in student_by_id.values()) / n

    quality_retention = round(student_avg_score_raw / teacher_avg_score_raw, 6)
    cost_savings_ratio = round((teacher_total_cost - student_total_cost) / teacher_total_cost, 6)
    speedup = round(teacher_avg_latency / student_avg_latency, 4) if student_avg_latency > 0 else 0.0

    rejection_reasons: list[str] = []
    if quality_retention < min_quality_retention:
        rejection_reasons.append("quality_below_threshold")
    if cost_savings_ratio < min_cost_savings_ratio:
        rejection_reasons.append("insufficient_cost_savings")

    return {
        "passed": len(rejection_reasons) == 0,
        "quality_retention": quality_retention,
        "cost_savings_ratio": cost_savings_ratio,
        "speedup": speedup,
        "teacher_avg_score": round(teacher_avg_score_raw, 6),
        "student_avg_score": round(student_avg_score_raw, 6),
        "rejection_reasons": rejection_reasons,
    }
