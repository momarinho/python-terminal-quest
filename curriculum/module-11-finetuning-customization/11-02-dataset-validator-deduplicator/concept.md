# SFT & DPO Dataset Validator and Deduplicator

Fine-tuning amplifies whatever is in your training data. Before launching a GPU job, every FDE pipeline should run a deterministic **dataset gate** to catch malformed rows, eval contamination, identical DPO preferences, oversized sequences, and duplicates.

## Contract Specification (`dataset_gate.py`)

Implement the following four functions in `dataset_gate.py`:

### 1. `normalize_text(text: str) -> str`
- Strips leading/trailing whitespace, collapses internal whitespace runs to a single space, and lowercases the string (e.g., `"  Hello   World\n"` -> `"hello world"`).
- Used for consistent duplicate detection and eval-leakage matching.

### 2. `estimate_tokens(text: str) -> int`
- Deterministic offline token estimator:
  - Strip whitespace from `text`. If empty, return `0`.
  - Otherwise return `(len(stripped) + 3) // 4` (ceiling of `len / 4`).

### 3. `validate_sft_dataset(records, eval_prompts=(), max_tokens=2048) -> dict`
Validates a list of SFT record dicts (`{"prompt": str, "response": str}`).
For each record at index `i` (0-based), apply checks in this exact priority order:
1. **Schema integrity (`"invalid_schema"`):** Record must be a `dict` with `"prompt"` and `"response"` both being `str` and non-empty after `.strip()`.
2. **Eval leakage (`"eval_leakage"`):** `normalize_text(prompt)` must not appear in `{normalize_text(p) for p in eval_prompts}`.
3. **Token length cap (`"token_limit_exceeded"`):** `estimate_tokens(prompt) + estimate_tokens(response) <= max_tokens`.
4. **Deduplication (`"duplicate"`):** Track seen `(normalize_text(prompt), normalize_text(response))` pairs; keep the first occurrence and reject subsequent duplicates.

### 4. `validate_dpo_dataset(records, eval_prompts=(), max_tokens=2048) -> dict`
Validates a list of DPO preference-pair dicts (`{"prompt": str, "chosen": str, "rejected": str}`).
For each record at index `i` (0-based), apply checks in this exact priority order:
1. **Schema integrity (`"invalid_schema"`):** Record must be a `dict` with `"prompt"`, `"chosen"`, and `"rejected"` all being `str` and non-empty after `.strip()`.
2. **Preference contrast (`"identical_preference"`):** `normalize_text(chosen) != normalize_text(rejected)`.
3. **Eval leakage (`"eval_leakage"`):** `normalize_text(prompt)` must not appear in normalized `eval_prompts`.
4. **Token length cap (`"token_limit_exceeded"`):** `estimate_tokens(prompt) + max(estimate_tokens(chosen), estimate_tokens(rejected)) <= max_tokens`.
5. **Deduplication (`"duplicate"`):** Track seen `(normalize_text(prompt), normalize_text(chosen), normalize_text(rejected))` triples; keep the first occurrence and reject subsequent duplicates.

### Return Structure
Both `validate_sft_dataset` and `validate_dpo_dataset` return:
```python
{
    "valid_records": [...],  # list of original accepted record dicts in input order
    "rejected": [{"index": int, "reason": str}, ...],
    "stats": {
        "total": int,
        "kept": int,
        "invalid_schema": int,
        "eval_leakage": int,
        "identical_preference": int,  # always 0 for SFT
        "token_limit_exceeded": int,
        "duplicate": int,
    },
}
```
