import pytest
from finetune_gate import (
    audit_dpo_dataset,
    evaluate_release_readiness,
    recommend_customization_strategy,
    size_lora_vram,
)


def test_recommend_customization_strategy_decision_tree() -> None:
    rag = recommend_customization_strategy(True, 500, 1000, 24.0, 0.03)
    assert rag["strategy"] == "RAG_AND_PROMPTING"
    assert rag["should_finetune"] is False

    few = recommend_customization_strategy(False, 50, 1000, 24.0, 0.20)
    assert few["strategy"] == "PROMPT_AND_FEW_SHOT"
    assert few["should_finetune"] is False

    distill = recommend_customization_strategy(False, 1000, 200, 24.0, 0.20)
    assert distill["strategy"] == "DISTILLATION_QLORA"
    assert distill["should_finetune"] is True

    qlora = recommend_customization_strategy(False, 1000, 600, 24.0, 0.20)
    assert qlora["strategy"] == "QLORA"

    lora = recommend_customization_strategy(False, 1000, 600, 80.0, 0.20)
    assert lora["strategy"] == "LORA"


def test_audit_dpo_dataset_blocks_leakage_even_with_valid_rows() -> None:
    records = [
        {"prompt": "Format JSON", "chosen": "{\"ok\": true}", "rejected": "ok true"},
        {"prompt": "Held out eval", "chosen": "A", "rejected": "B"},
        {"prompt": "Same", "chosen": "yes", "rejected": "YES"},
    ]
    res = audit_dpo_dataset(records, eval_prompts=["held out eval"], min_valid_records=1)
    assert res["valid_count"] == 1
    assert res["leakage_count"] == 1
    assert res["passed"] is False


def test_evaluate_release_readiness_pass_and_multi_block() -> None:
    ready = evaluate_release_readiness(
        strategy_params={
            "needs_fresh_facts": False,
            "has_labeled_pairs": 500,
            "latency_budget_ms": 500,
            "target_vram_gb": 24.0,
            "quality_gap_with_prompting": 0.15,
        },
        dpo_records=[
            {"prompt": "Cite policy", "chosen": "Per Section 2...", "rejected": "Trust me."}
        ],
        eval_prompts=["Unrelated eval"],
        sizing_params={
            "total_base_params": 7_000_000_000,
            "in_features": 4096,
            "out_features": 4096,
            "rank": 16,
            "num_adapted_matrices": 32,
            "quant_bits": 4,
            "gpu_vram_gb": 24.0,
        },
        baseline_scores={"mmlu": 0.72, "ifeval": 0.80},
        candidate_scores={"mmlu": 0.71, "ifeval": 0.81},
    )
    assert ready["ready"] is True
    assert ready["blocking_reasons"] == []

    blocked = evaluate_release_readiness(
        strategy_params={
            "needs_fresh_facts": True,
            "has_labeled_pairs": 50,
            "latency_budget_ms": 500,
            "target_vram_gb": 24.0,
            "quality_gap_with_prompting": 0.02,
        },
        dpo_records=[
            {"prompt": "Leaked", "chosen": "A", "rejected": "A"},
        ],
        eval_prompts=["Leaked"],
        sizing_params={
            "total_base_params": 70_000_000_000,
            "in_features": 8192,
            "out_features": 8192,
            "rank": 16,
            "num_adapted_matrices": 64,
            "quant_bits": 4,
            "gpu_vram_gb": 24.0,
        },
        baseline_scores={"mmlu": 0.72, "ifeval": 0.80},
        candidate_scores={"mmlu": 0.65, "ifeval": 0.80},
    )
    assert blocked["ready"] is False
    assert blocked["blocking_reasons"] == [
        "strategy_advises_no_finetune",
        "dpo_dataset_gate_failed",
        "vram_budget_exceeded",
        "catastrophic_forgetting_detected",
    ]
    assert blocked["forgetting_report"]["regressed_benchmarks"] == ["mmlu"]

    with pytest.raises(ValueError):
        size_lora_vram(0, 10, 10, 4, 1)
