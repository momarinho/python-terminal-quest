from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def normalize_text(text: str) -> str:
    """Lowercase and collapse all whitespace runs to a single space."""
    raise NotImplementedError("Implement normalize_text")


def estimate_tokens(text: str) -> int:
    """Return 0 for blank text, else ceiling(len(text.strip()) / 4)."""
    raise NotImplementedError("Implement estimate_tokens")


def validate_sft_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Validate and deduplicate SFT records ({'prompt': str, 'response': str}).

    Rejection reasons in priority order:
      1. 'invalid_schema'
      2. 'eval_leakage'
      3. 'token_limit_exceeded'
      4. 'duplicate'

    Returns:
      {
        'valid_records': list[dict[str, Any]],
        'rejected': list[{'index': int, 'reason': str}],
        'stats': {
          'total': int,
          'kept': int,
          'invalid_schema': int,
          'eval_leakage': int,
          'identical_preference': int,
          'token_limit_exceeded': int,
          'duplicate': int,
        },
      }
    """
    raise NotImplementedError("Implement validate_sft_dataset")


def validate_dpo_dataset(
    records: list[dict[str, Any]],
    eval_prompts: Iterable[str] = (),
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Validate and deduplicate DPO records ({'prompt': str, 'chosen': str, 'rejected': str}).

    Rejection reasons in priority order:
      1. 'invalid_schema'
      2. 'identical_preference'
      3. 'eval_leakage'
      4. 'token_limit_exceeded'
      5. 'duplicate'

    Returns the same summary dict structure as validate_sft_dataset.
    """
    raise NotImplementedError("Implement validate_dpo_dataset")
