from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def normalize_text(text: str) -> str:
    """Lowercase and collapse all whitespace runs to a single space."""
    return " ".join(text.lower().split())


def estimate_tokens(text: str) -> int:
    """Return 0 for blank text, else ceiling(len(text.strip()) / 4)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return (len(stripped) + 3) // 4


def _init_stats(total: int) -> dict[str, int]:
    return {
        "total": total,
        "kept": 0,
        "invalid_schema": 0,
        "eval_leakage": 0,
        "identical_preference": 0,
        "token_limit_exceeded": 0,
        "duplicate": 0,
    }


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_sft_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Validate and deduplicate SFT records ({'prompt': str, 'response': str})."""
    normalized_eval = {normalize_text(p) for p in eval_prompts if isinstance(p, str) and p.strip()}
    seen: set[tuple[str, str]] = set()
    valid_records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    stats = _init_stats(len(records))

    for index, record in enumerate(records):
        if not isinstance(record, dict) or not (
            _is_non_empty_str(record.get("prompt")) and _is_non_empty_str(record.get("response"))
        ):
            reason = "invalid_schema"
        else:
            prompt = record["prompt"]
            response = record["response"]
            norm_prompt = normalize_text(prompt)
            norm_response = normalize_text(response)
            if norm_prompt in normalized_eval:
                reason = "eval_leakage"
            elif estimate_tokens(prompt) + estimate_tokens(response) > max_tokens:
                reason = "token_limit_exceeded"
            elif (norm_prompt, norm_response) in seen:
                reason = "duplicate"
            else:
                seen.add((norm_prompt, norm_response))
                valid_records.append(record)
                stats["kept"] += 1
                continue

        rejected.append({"index": index, "reason": reason})
        stats[reason] += 1

    return {"valid_records": valid_records, "rejected": rejected, "stats": stats}


def validate_dpo_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Validate and deduplicate DPO records ({'prompt': str, 'chosen': str, 'rejected': str})."""
    normalized_eval = {normalize_text(p) for p in eval_prompts if isinstance(p, str) and p.strip()}
    seen: set[tuple[str, str, str]] = set()
    valid_records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    stats = _init_stats(len(records))

    for index, record in enumerate(records):
        if not isinstance(record, dict) or not (
            _is_non_empty_str(record.get("prompt"))
            and _is_non_empty_str(record.get("chosen"))
            and _is_non_empty_str(record.get("rejected"))
        ):
            reason = "invalid_schema"
        else:
            prompt = record["prompt"]
            chosen = record["chosen"]
            rejected_text = record["rejected"]
            norm_prompt = normalize_text(prompt)
            norm_chosen = normalize_text(chosen)
            norm_rejected = normalize_text(rejected_text)
            if norm_chosen == norm_rejected:
                reason = "identical_preference"
            elif norm_prompt in normalized_eval:
                reason = "eval_leakage"
            elif (
                estimate_tokens(prompt)
                + max(estimate_tokens(chosen), estimate_tokens(rejected_text))
                > max_tokens
            ):
                reason = "token_limit_exceeded"
            elif (norm_prompt, norm_chosen, norm_rejected) in seen:
                reason = "duplicate"
            else:
                seen.add((norm_prompt, norm_chosen, norm_rejected))
                valid_records.append(record)
                stats["kept"] += 1
                continue

        rejected.append({"index": index, "reason": reason})
        stats[reason] += 1

    return {"valid_records": valid_records, "rejected": rejected, "stats": stats}
