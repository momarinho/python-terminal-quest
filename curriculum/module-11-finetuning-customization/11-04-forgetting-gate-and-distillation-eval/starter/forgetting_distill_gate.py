from __future__ import annotations

from typing import Any


def evaluate_forgetting_gate(
    baseline_scores: dict[str, float],
    candidate_scores: dict[str, float],
    max_drop_per_benchmark: float = 0.02,
    max_avg_drop: float = 0.015,
) -> dict[str, Any]:
    """Evaluate post-finetuning general benchmarks for catastrophic forgetting.

    Raises ValueError if baseline_scores is empty or benchmark keys differ.
    Returns:
      {
        'passed': bool,
        'avg_drop': float,
        'regressed_benchmarks': list[str],
        'deltas': dict[str, float],
        'reason': 'ok' | 'per_benchmark_regression' | 'avg_regression',
      }
    """
    raise NotImplementedError("Implement evaluate_forgetting_gate")


def evaluate_distillation(
    teacher_results: list[dict[str, Any]],
    student_results: list[dict[str, Any]],
    min_quality_retention: float = 0.90,
    min_cost_savings_ratio: float = 0.50,
) -> dict[str, Any]:
    """Compare distilled student SLM vs teacher frontier model on quality, cost, and speed.

    Each item has keys: 'id', 'score', 'cost_usd', 'latency_ms'.
    Raises ValueError on empty inputs, mismatched IDs, or non-positive teacher totals.
    Returns:
      {
        'passed': bool,
        'quality_retention': float,
        'cost_savings_ratio': float,
        'speedup': float,
        'teacher_avg_score': float,
        'student_avg_score': float,
        'rejection_reasons': list[str],  # 'quality_below_threshold', 'insufficient_cost_savings'
      }
    """
    raise NotImplementedError("Implement evaluate_distillation")
