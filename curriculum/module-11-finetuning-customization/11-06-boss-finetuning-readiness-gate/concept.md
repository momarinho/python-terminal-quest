# Boss: Enterprise Fine-Tuning Readiness, LoRA Sizing & DPO Dataset Gate

As the lead FDE on an enterprise customization rollout, you must prevent costly, unverified fine-tuning runs from shipping to production. You will build `finetune_gate.py`, a unified **Enterprise Fine-Tuning Readiness Gate** that enforces strategy discipline, DPO dataset hygiene, QLoRA/LoRA VRAM sizing, and post-training forgetting checks.

## Contract Specification (`finetune_gate.py`)

Implement the following four functions:

### 1. `recommend_customization_strategy(needs_fresh_facts, has_labeled_pairs, latency_budget_ms, target_vram_gb, quality_gap_with_prompting) -> dict`
Deterministic FDE decision tree (evaluate in this exact order):
1. If `needs_fresh_facts` is `True` and `quality_gap_with_prompting <= 0.05`:
   - `strategy = "RAG_AND_PROMPTING"`, `should_finetune = False`, `reason = "volatile_facts_covered_by_rag"`
2. Else if `has_labeled_pairs < 100`:
   - `strategy = "PROMPT_AND_FEW_SHOT"`, `should_finetune = False`, `reason = "insufficient_labeled_data"`
3. Else if `latency_budget_ms <= 250`:
   - `strategy = "DISTILLATION_QLORA"`, `should_finetune = True`, `reason = "low_latency_requires_distilled_slm"`
4. Else if `target_vram_gb <= 24.0`:
   - `strategy = "QLORA"`, `should_finetune = True`, `reason = "vram_constrained_use_4bit_qlora"`
5. Else:
   - `strategy = "LORA"`, `should_finetune = True`, `reason = "sufficient_vram_use_16bit_lora"`

Returns `{"strategy": str, "should_finetune": bool, "reason": str}`.

### 2. `audit_dpo_dataset(records, eval_prompts=(), max_tokens=2048, min_valid_records=1) -> dict`
- Normalize text with `" ".join(text.lower().split())` and estimate tokens with `0` if blank else `(len(text.strip()) + 3) // 4`.
- Reject each record at the first failing rule (in priority order):
  1. `"invalid_schema"`: record is not a `dict` or any of `"prompt"`, `"chosen"`, `"rejected"` is not a non-empty `str` after `.strip()`.
  2. `"identical_preference"`: `norm(chosen) == norm(rejected)`.
  3. `"eval_leakage"`: `norm(prompt)` is in normalized `eval_prompts`.
  4. `"token_limit_exceeded"`: `estimate_tokens(prompt) + max(estimate_tokens(chosen), estimate_tokens(rejected)) > max_tokens`.
  5. `"duplicate"`: `(norm(prompt), norm(chosen), norm(rejected))` already seen.
- `passed = len(valid_records) >= min_valid_records and leakage_count == 0`
- Returns:
  ```python
  {
      "passed": bool,
      "valid_count": int,
      "rejected_count": int,
      "leakage_count": int,
      "valid_records": list[dict[str, Any]],
      "rejected": list[dict[str, Any]],  # [{"index": int, "reason": str}]
  }
  ```

### 3. `size_lora_vram(total_base_params, in_features, out_features, rank, num_adapted_matrices, quant_bits=4, gpu_vram_gb=24.0, activation_overhead_gb=1.5) -> dict`
- Raises `ValueError` if `total_base_params <= 0`, `in_features <= 0`, `out_features <= 0`, `rank <= 0`, `num_adapted_matrices < 0`, `quant_bits <= 0`, or `gpu_vram_gb <= 0`.
- `lora_params = num_adapted_matrices * rank * (in_features + out_features)`
- `trainable_ratio = round(lora_params / (total_base_params + lora_params), 6)`
- Using `GIB = 1024 ** 3`:
  - `base_bytes = total_base_params * (quant_bits / 8.0)`
  - `trainable_bytes = lora_params * (2 + 2 + 8)` (bf16 weights + bf16 grads + 8-byte AdamW states)
  - `total_vram_gb = round((base_bytes + trainable_bytes) / GIB + activation_overhead_gb, 4)`
  - `fits = total_vram_gb <= gpu_vram_gb`
- Returns:
  ```python
  {
      "lora_params": int,
      "trainable_ratio": float,
      "total_vram_gb": float,
      "fits": bool,
  }
  ```

### 4. `evaluate_release_readiness(strategy_params, dpo_records, eval_prompts, sizing_params, baseline_scores, candidate_scores, max_drop_per_benchmark=0.02, min_valid_records=1) -> dict`
Orchestrates all four gates into a final go/no-go decision:
1. Calls `recommend_customization_strategy(**strategy_params)`.
2. Calls `audit_dpo_dataset(dpo_records, eval_prompts=eval_prompts, min_valid_records=min_valid_records)`.
3. Calls `size_lora_vram(**sizing_params)`.
4. Checks forgetting across `baseline_scores` vs `candidate_scores`:
   - Raises `ValueError` if `baseline_scores` is empty or keys differ from `candidate_scores`.
   - `regressed = sorted(k for k in baseline_scores if (baseline_scores[k] - candidate_scores[k]) > max_drop_per_benchmark)`
   - `forgetting_passed = len(regressed) == 0`
- Collect `blocking_reasons` (in this order):
  - `"strategy_advises_no_finetune"` if `not strategy_report["should_finetune"]`
  - `"dpo_dataset_gate_failed"` if `not dataset_report["passed"]`
  - `"vram_budget_exceeded"` if `not sizing_report["fits"]`
  - `"catastrophic_forgetting_detected"` if `not forgetting_passed`
- `ready = len(blocking_reasons) == 0`
- Returns:
  ```python
  {
      "ready": bool,
      "blocking_reasons": list[str],
      "strategy_report": dict,
      "dataset_report": dict,
      "sizing_report": dict,
      "forgetting_report": {"passed": bool, "regressed_benchmarks": list[str]},
  }
  ```
