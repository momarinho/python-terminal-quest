from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def recommend_customization_strategy(
    needs_fresh_facts: bool,
    has_labeled_pairs: int,
    latency_budget_ms: int,
    target_vram_gb: float,
    quality_gap_with_prompting: float,
) -> dict[str, Any]:
    """Recommend customization strategy and whether fine-tuning is justified.

    Returns {'strategy': str, 'should_finetune': bool, 'reason': str}.
    """
    raise NotImplementedError("Implement recommend_customization_strategy")


def audit_dpo_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
    min_valid_records: int = 1,
) -> dict[str, Any]:
    """Audit DPO preference pairs for schema, contrast, leakage, length, and duplicates.

    Returns:
      {
        'passed': bool,
        'valid_count': int,
        'rejected_count': int,
        'leakage_count': int,
        'valid_records': list[dict[str, Any]],
        'rejected': list[dict[str, Any]],
      }
    """
    raise NotImplementedError("Implement audit_dpo_dataset")


def size_lora_vram(
    total_base_params: int,
    in_features: int,
    out_features: int,
    rank: int,
    num_adapted_matrices: int,
    quant_bits: int = 4,
    gpu_vram_gb: float = 24.0,
    activation_overhead_gb: float = 1.5,
) -> dict[str, Any]:
    """Compute LoRA trainable ratio and QLoRA/LoRA VRAM fit in GiB (1024**3).

    Returns {'lora_params': int, 'trainable_ratio': float, 'total_vram_gb': float, 'fits': bool}.
    """
    raise NotImplementedError("Implement size_lora_vram")


def evaluate_release_readiness(
    strategy_params: dict[str, Any],
    dpo_records: list[dict[str, Any]],
    eval_prompts: Iterable[str],
    sizing_params: dict[str, Any],
    baseline_scores: dict[str, float],
    candidate_scores: dict[str, float],
    max_drop_per_benchmark: float = 0.02,
    min_valid_records: int = 1,
) -> dict[str, Any]:
    """Run all 4 readiness gates and return unified go/no-go release report."""
    raise NotImplementedError("Implement evaluate_release_readiness")
