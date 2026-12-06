from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict


class TokenEstimator(Protocol):
    def count_tokens(self, text: str) -> int: ...


class WhitespaceTokenEstimator:
    """Deterministic word-count token estimator."""

    def count_tokens(self, text: str) -> int:
        return len(text.split())


class ContextBudgetError(ValueError):
    """Raised when mandatory system prompt and pinned facts exceed max_tokens."""


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant", "tool"]
    content: str
    pinned: bool = False


class CompactedContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[dict[str, str]]
    pinned_facts: list[str]
    compacted_summary: str
    dropped_turn_count: int
    kept_recent_count: int
    total_tokens: int


class ContextCompactor:
    """Deterministic context window compactor.

    Contract:
    - __init__(system_prompt, max_tokens, *, recent_turns_to_keep=2, estimator=None):
      Raise ValueError if max_tokens < 1 or recent_turns_to_keep < 0.
    - compact(history, *, pinned_facts=()) -> CompactedContext:
      1. Preserve system_prompt as first system message.
      2. Collect pinned_facts + [f"[{t.role}] {t.content}" for t in history if t.pinned].
         If non-empty, emit a second system message starting with "PINNED_FACTS:\\n"
         and "- <fact>" lines.
      3. Raise ContextBudgetError if mandatory base messages alone exceed max_tokens.
      4. Keep up to recent_turns_to_keep trailing non-pinned turns verbatim; fold older
         non-pinned turns into "[COMPACTED_HISTORY] role: content[:60] | ...".
      5. If total tokens exceed max_tokens, evict oldest recent turns into stale summary,
         then trim summary words if needed so total_tokens <= max_tokens.
    """

    def __init__(
        self,
        system_prompt: str,
        max_tokens: int,
        *,
        recent_turns_to_keep: int = 2,
        estimator: TokenEstimator | None = None,
    ) -> None:
        raise NotImplementedError("Implement ContextCompactor.__init__")

    def compact(
        self,
        history: Sequence[Turn],
        *,
        pinned_facts: Sequence[str] = (),
    ) -> CompactedContext:
        raise NotImplementedError("Implement ContextCompactor.compact")
