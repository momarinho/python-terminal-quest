from __future__ import annotations

from collections.abc import Iterable
from typing import Any

GIB = 1024**3


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _estimate_tokens(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    return (len(stripped) + 3) // 4


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def recommend_customization_strategy(
    needs_fresh_facts: bool,
    has_labeled_pairs: int,
    latency_budget_ms: int,
    target_vram_gb: float,
    quality_gap_with_prompting: float,
) -> dict[str, Any]:
    """Recommend customization strategy and whether fine-tuning is justified."""
    if needs_fresh_facts and quality_gap_with_prompting <= 0.05:
        return {
            "strategy": "RAG_AND_PROMPTING",
            "should_finetune": False,
            "reason": "volatile_facts_covered_by_rag",
        }
    if has_labeled_pairs < 100:
        return {
            "strategy": "PROMPT_AND_FEW_SHOT",
            "should_finetune": False,
            "reason": "insufficient_labeled_data",
        }
    if latency_budget_ms <= 250:
        return {
            "strategy": "DISTILLATION_QLORA",
            "should_finetune": True,
            "reason": "low_latency_requires_distilled_slm",
        }
    if target_vram_gb <= 24.0:
        return {
            "strategy": "QLORA",
            "should_finetune": True,
            "reason": "vram_constrained_use_4bit_qlora",
        }
    return {
        "strategy": "LORA",
        "should_finetune": True,
        "reason": "sufficient_vram_use_16bit_lora",
    }


def audit_dpo_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
    min_valid_records: int = 1,
) -> dict[str, Any]:
    """Audit DPO preference pairs for schema, contrast, leakage, length, and duplicates."""
    normalized_eval = {_normalize(p) for p in eval_prompts if _is_non_empty_str(p)}
    seen: set[tuple[str, str, str]] = set()
    valid_records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    leakage_count = 0

    for index, record in enumerate(records):
        if not isinstance(record, dict) or not (
            _is_non_empty_str(record.get("prompt"))
            and _is_non_empty_str(record.get("chosen"))
            and _is_non_empty_str(record.get("rejected"))
        ):
            rejected.append({"index": index, "reason": "invalid_schema"})
            continue

        prompt = record["prompt"]
        chosen = record["chosen"]
        rejected_text = record["rejected"]
        norm_prompt = _normalize(prompt)
        norm_chosen = _normalize(chosen)
        norm_rejected = _normalize(rejected_text)

        if norm_chosen == norm_rejected:
            rejected.append({"index": index, "reason": "identical_preference"})
        elif norm_prompt in normalized_eval:
            leakage_count += 1
            rejected.append({"index": index, "reason": "eval_leakage"})
        elif (
            _estimate_tokens(prompt)
            + max(_estimate_tokens(chosen), _estimate_tokens(rejected_text))
            > max_tokens
        ):
            rejected.append({"index": index, "reason": "token_limit_exceeded"})
        elif (norm_prompt, norm_chosen, norm_rejected) in seen:
            rejected.append({"index": index, "reason": "duplicate"})
        else:
            seen.add((norm_prompt, norm_chosen, norm_rejected))
            valid_records.append(record)

    passed = len(valid_records) >= min_valid_records and leakage_count == 0
    return {
        "passed": passed,
        "valid_count": len(valid_records),
        "rejected_count": len(rejected),
        "leakage_count": leakage_count,
        "valid_records": valid_records,
        "rejected": rejected,
    }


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
    """Compute LoRA trainable ratio and QLoRA/LoRA VRAM fit in GiB (1024**3)."""
    if (
        total_base_params <= 0
        or in_features <= 0
        or out_features <= 0
        or rank <= 0
        or num_adapted_matrices < 0
        or quant_bits <= 0
        or gpu_vram_gb <= 0
    ):
        raise ValueError("Invalid LoRA sizing parameters")

    lora_params = num_adapted_matrices * rank * (in_features + out_features)
    trainable_ratio = round(lora_params / (total_base_params + lora_params), 6)
    base_bytes = total_base_params * (quant_bits / 8.0)
    trainable_bytes = lora_params * (2 + 2 + 8)
    total_vram_gb = round((base_bytes + trainable_bytes) / GIB + activation_overhead_gb, 4)
    return {
        "lora_params": lora_params,
        "trainable_ratio": trainable_ratio,
        "total_vram_gb": total_vram_gb,
        "fits": total_vram_gb <= gpu_vram_gb,
    }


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
    if not baseline_scores or set(baseline_scores.keys()) != set(candidate_scores.keys()):
        raise ValueError("baseline_scores and candidate_scores must be non-empty with identical keys")

    strategy_report = recommend_customization_strategy(**strategy_params)
    dataset_report = audit_dpo_dataset(
        dpo_records,
        eval_prompts=eval_prompts,
        min_valid_records=min_valid_records,
    )
    sizing_report = size_lora_vram(**sizing_params)

    regressed = sorted(
        k
        for k in baseline_scores
        if (float(baseline_scores[k]) - float(candidate_scores[k])) > max_drop_per_benchmark
    )
    forgetting_passed = len(regressed) == 0
    forgetting_report = {
        "passed": forgetting_passed,
        "regressed_benchmarks": regressed,
    }

    blocking_reasons: list[str] = []
    if not strategy_report["should_finetune"]:
        blocking_reasons.append("strategy_advises_no_finetune")
    if not dataset_report["passed"]:
        blocking_reasons.append("dpo_dataset_gate_failed")
    if not sizing_report["fits"]:
        blocking_reasons.append("vram_budget_exceeded")
    if not forgetting_passed:
        blocking_reasons.append("catastrophic_forgetting_detected")

    return {
        "ready": len(blocking_reasons) == 0,
        "blocking_reasons": blocking_reasons,
        "strategy_report": strategy_report,
        "dataset_report": dataset_report,
        "sizing_report": sizing_report,
        "forgetting_report": forgetting_report,
    }
