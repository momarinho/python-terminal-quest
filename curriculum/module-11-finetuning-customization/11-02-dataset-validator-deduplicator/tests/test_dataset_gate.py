from dataset_gate import (
    estimate_tokens,
    normalize_text,
    validate_dpo_dataset,
    validate_sft_dataset,
)


def test_normalize_and_estimate_tokens() -> None:
    assert normalize_text("  Hello   WORLD \n\t ") == "hello world"
    assert estimate_tokens("") == 0
    assert estimate_tokens("   \n ") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2


def test_validate_sft_dataset_filters_and_deduplicates() -> None:
    records = [
        {"prompt": "Summarize ticket #1", "response": "Customer asked for refund."},
        {"prompt": "  summarize   ticket #1 ", "response": "customer asked for refund."},
        {"prompt": "", "response": "Missing prompt"},
        {"prompt": "What is our SLA?", "response": "99.9% uptime"},
        {"prompt": "Long prompt " * 20, "response": "Short"},
    ]
    result = validate_sft_dataset(
        records,
        eval_prompts=["what is our sla?"],
        max_tokens=30,
    )
    assert len(result["valid_records"]) == 1
    assert result["valid_records"][0]["prompt"] == "Summarize ticket #1"
    assert result["rejected"] == [
        {"index": 1, "reason": "duplicate"},
        {"index": 2, "reason": "invalid_schema"},
        {"index": 3, "reason": "eval_leakage"},
        {"index": 4, "reason": "token_limit_exceeded"},
    ]
    assert result["stats"] == {
        "total": 5,
        "kept": 1,
        "invalid_schema": 1,
        "eval_leakage": 1,
        "identical_preference": 0,
        "token_limit_exceeded": 1,
        "duplicate": 1,
    }


def test_validate_dpo_dataset_checks_contrast_leakage_and_caps() -> None:
    records = [
        {"prompt": "Explain LoRA", "chosen": "Low-rank adapters.", "rejected": "Full retrain."},
        {"prompt": "Tone check", "chosen": "Hi there!", "rejected": "  hi   there! "},
        {"prompt": "Eval question", "chosen": "Good", "rejected": "Bad"},
        {"prompt": "Explain LoRA", "chosen": "Low-rank adapters.", "rejected": "Full retrain."},
        {"prompt": "Big", "chosen": "x" * 100, "rejected": "y"},
        {"prompt": "Missing rejected", "chosen": "ok"},
    ]
    result = validate_dpo_dataset(
        records,
        eval_prompts=["  eval   question "],
        max_tokens=20,
    )
    assert len(result["valid_records"]) == 1
    assert result["rejected"] == [
        {"index": 1, "reason": "identical_preference"},
        {"index": 2, "reason": "eval_leakage"},
        {"index": 3, "reason": "duplicate"},
        {"index": 4, "reason": "token_limit_exceeded"},
        {"index": 5, "reason": "invalid_schema"},
    ]
    assert result["stats"] == {
        "total": 6,
        "kept": 1,
        "invalid_schema": 1,
        "eval_leakage": 1,
        "identical_preference": 1,
        "token_limit_exceeded": 1,
        "duplicate": 1,
    }
