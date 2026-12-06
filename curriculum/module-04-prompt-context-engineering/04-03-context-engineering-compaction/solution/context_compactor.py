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
    """Deterministic context window compactor."""

    def __init__(
        self,
        system_prompt: str,
        max_tokens: int,
        *,
        recent_turns_to_keep: int = 2,
        estimator: TokenEstimator | None = None,
    ) -> None:
        if max_tokens < 1:
            raise ValueError("max_tokens must be >= 1")
        if recent_turns_to_keep < 0:
            raise ValueError("recent_turns_to_keep must be >= 0")
        self.system_prompt = system_prompt
        self.max_tokens = max_tokens
        self.recent_turns_to_keep = recent_turns_to_keep
        self.estimator: TokenEstimator = estimator or WhitespaceTokenEstimator()

    def _count_messages(self, messages: Sequence[dict[str, str]]) -> int:
        return sum(self.estimator.count_tokens(msg["content"]) for msg in messages)

    @staticmethod
    def _build_summary(stale: Sequence[Turn]) -> str:
        if not stale:
            return ""
        snippets = " | ".join(f"{t.role}: {t.content[:60]}" for t in stale)
        return f"[COMPACTED_HISTORY] {snippets}"

    def _fit_summary(self, summary: str, remaining_tokens: int) -> str:
        if not summary or remaining_tokens <= 0:
            return ""
        if self.estimator.count_tokens(summary) <= remaining_tokens:
            return summary
        words = summary.split()
        while words and self.estimator.count_tokens(" ".join(words)) > remaining_tokens:
            words.pop()
        if len(words) <= 1:
            return ""
        return " ".join(words)

    def compact(
        self,
        history: Sequence[Turn],
        *,
        pinned_facts: Sequence[str] = (),
    ) -> CompactedContext:
        all_pinned = list(pinned_facts) + [
            f"[{t.role}] {t.content}" for t in history if t.pinned
        ]
        base_messages: list[dict[str, str]] = [
            {"role": "system", "content": self.system_prompt}
        ]
        if all_pinned:
            facts_block = "PINNED_FACTS:\n" + "\n".join(f"- {fact}" for fact in all_pinned)
            base_messages.append({"role": "system", "content": facts_block})

        base_tokens = self._count_messages(base_messages)
        if base_tokens > self.max_tokens:
            raise ContextBudgetError(
                f"Mandatory context ({base_tokens} tokens) exceeds max_tokens ({self.max_tokens})"
            )

        non_pinned = [t for t in history if not t.pinned]
        if self.recent_turns_to_keep == 0:
            stale = list(non_pinned)
            recent: list[Turn] = []
        else:
            stale = list(non_pinned[: -self.recent_turns_to_keep])
            recent = list(non_pinned[-self.recent_turns_to_keep :])

        while recent:
            summary = self._build_summary(stale)
            candidate = list(base_messages)
            if summary:
                candidate.append({"role": "system", "content": summary})
            candidate.extend({"role": t.role, "content": t.content} for t in recent)
            if self._count_messages(candidate) <= self.max_tokens:
                return CompactedContext(
                    messages=candidate,
                    pinned_facts=all_pinned,
                    compacted_summary=summary,
                    dropped_turn_count=len(stale),
                    kept_recent_count=len(recent),
                    total_tokens=self._count_messages(candidate),
                )
            stale.append(recent.pop(0))

        remaining = self.max_tokens - base_tokens
        fitted_summary = self._fit_summary(self._build_summary(stale), remaining)
        final_messages = list(base_messages)
        if fitted_summary:
            final_messages.append({"role": "system", "content": fitted_summary})

        return CompactedContext(
            messages=final_messages,
            pinned_facts=all_pinned,
            compacted_summary=fitted_summary,
            dropped_turn_count=len(stale),
            kept_recent_count=0,
            total_tokens=self._count_messages(final_messages),
        )
