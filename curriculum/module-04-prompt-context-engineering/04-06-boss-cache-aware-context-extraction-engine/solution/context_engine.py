from __future__ import annotations

import json
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ChatLLMProtocol(Protocol):
    def complete(self, messages: Sequence[dict[str, str]], *, temperature: float = 0.0) -> str: ...


class ContextBudgetError(ValueError):
    """Raised when mandatory prefix, pinned facts, and user query exceed max_tokens."""


class RepairExhaustedError(RuntimeError):
    """Raised when structured output validation fails after all repair attempts."""


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant", "tool"]
    content: str
    pinned: bool = False


class TicketDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=1)
    priority: Literal["p1", "p2", "p3", "p4"]
    queue: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class EngineMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_calls: int
    total_input_tokens: int
    cached_tokens: int
    uncached_tokens: int
    cache_hit_rate: float
    total_cost_usd: Decimal


class EngineResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: TicketDecision
    repair_attempts: int
    messages: list[dict[str, str]]
    compacted_summary: str
    cache_metrics: EngineMetrics


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def redact_pii(text: str) -> str:
    """Replace emails with [REDACTED_EMAIL] and SSNs with [REDACTED_SSN]."""
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    return SSN_RE.sub("[REDACTED_SSN]", redacted)


def canonicalize_tools(tools: Sequence[dict[str, Any]]) -> str:
    """Sort tools by 'name' and serialize with sort_keys=True and compact separators."""
    sorted_tools = sorted(tools, key=lambda t: str(t.get("name", "")))
    return json.dumps(sorted_tools, sort_keys=True, separators=(",", ":"))


class PrefixCacheTracker:
    """Tracks prefix KV-cache hits and Decimal token costs across LLM calls."""

    UNCACHED_PER_1K = Decimal("0.003")
    CACHED_PER_1K = Decimal("0.0003")

    def __init__(self, min_prefix_tokens: int = 8) -> None:
        self.min_prefix_tokens = min_prefix_tokens
        self._seen_prefixes: list[list[str]] = []
        self._total_calls = 0
        self._total_tokens = 0
        self._cached_tokens = 0

    @staticmethod
    def _tokenize(messages: Sequence[dict[str, str]]) -> list[str]:
        return [f"{m['role']}:{tok}" for m in messages for tok in m["content"].split()]

    def record(self, messages: Sequence[dict[str, str]]) -> None:
        tokens = self._tokenize(messages)
        self._total_calls += 1
        self._total_tokens += len(tokens)
        best_lcp = 0
        for prev in self._seen_prefixes:
            lcp = 0
            for a, b in zip(tokens, prev, strict=False):
                if a != b:
                    break
                lcp += 1
            if lcp > best_lcp:
                best_lcp = lcp
        if best_lcp >= self.min_prefix_tokens:
            self._cached_tokens += best_lcp
        self._seen_prefixes.append(tokens)

    def snapshot(self) -> EngineMetrics:
        uncached = self._total_tokens - self._cached_tokens
        hit_rate = (self._cached_tokens / self._total_tokens) if self._total_tokens > 0 else 0.0
        cost = (
            Decimal(uncached) / Decimal(1000) * self.UNCACHED_PER_1K
            + Decimal(self._cached_tokens) / Decimal(1000) * self.CACHED_PER_1K
        ).quantize(Decimal("0.000001"))
        return EngineMetrics(
            total_calls=self._total_calls,
            total_input_tokens=self._total_tokens,
            cached_tokens=self._cached_tokens,
            uncached_tokens=uncached,
            cache_hit_rate=hit_rate,
            total_cost_usd=cost,
        )


class ContextExtractionEngine:
    """Cache-aware context compaction + bounded structured extraction engine."""

    def __init__(
        self,
        system_instructions: str,
        tools: Sequence[dict[str, Any]],
        few_shot_examples: Sequence[str],
        max_tokens: int,
        *,
        recent_turns_to_keep: int = 2,
        max_repairs: int = 2,
    ) -> None:
        if max_tokens < 1:
            raise ValueError("max_tokens must be >= 1")
        if recent_turns_to_keep < 0:
            raise ValueError("recent_turns_to_keep must be >= 0")
        if max_repairs < 0:
            raise ValueError("max_repairs must be >= 0")

        self.max_tokens = max_tokens
        self.recent_turns_to_keep = recent_turns_to_keep
        self.max_repairs = max_repairs
        self.tracker = PrefixCacheTracker(min_prefix_tokens=8)

        examples_block = "\n".join(few_shot_examples)
        self.static_system_prompt = (
            f"{system_instructions}\n"
            f"TOOLS: {canonicalize_tools(tools)}\n"
            f"EXAMPLES:\n{examples_block}"
        )

    @staticmethod
    def _count_tokens(messages: Sequence[dict[str, str]]) -> int:
        return sum(len(m["content"].split()) for m in messages)

    @staticmethod
    def _build_summary(stale: Sequence[Turn]) -> str:
        if not stale:
            return ""
        snippets = " | ".join(f"{t.role}: {t.content[:60]}" for t in stale)
        return f"[COMPACTED_HISTORY] {snippets}"

    @staticmethod
    def _fit_summary(summary: str, remaining_tokens: int) -> str:
        if not summary or remaining_tokens <= 0:
            return ""
        words = summary.split()
        if len(words) <= remaining_tokens:
            return summary
        trimmed = words[:remaining_tokens]
        if len(trimmed) <= 1:
            return ""
        return " ".join(trimmed)

    def _assemble_messages(
        self,
        *,
        request_id: str,
        timestamp_iso: str,
        user_query: str,
        history: Sequence[Turn],
        pinned_facts: Sequence[str],
    ) -> tuple[list[dict[str, str]], str]:
        redacted_history = [
            Turn(role=t.role, content=redact_pii(t.content), pinned=t.pinned)
            for t in history
        ]
        all_pinned = [redact_pii(f) for f in pinned_facts] + [
            f"[{t.role}] {t.content}" for t in redacted_history if t.pinned
        ]

        base_messages: list[dict[str, str]] = [
            {"role": "system", "content": self.static_system_prompt}
        ]
        if all_pinned:
            facts_block = "PINNED_FACTS:\n" + "\n".join(f"- {f}" for f in all_pinned)
            base_messages.append({"role": "system", "content": facts_block})

        tail_user = {
            "role": "user",
            "content": (
                f"meta: time={timestamp_iso} req={request_id}\n"
                f"{redact_pii(user_query)}"
            ),
        }

        mandatory_tokens = self._count_tokens([*base_messages, tail_user])
        if mandatory_tokens > self.max_tokens:
            raise ContextBudgetError(
                f"Mandatory messages ({mandatory_tokens} tokens) exceed max_tokens ({self.max_tokens})"
            )

        non_pinned = [t for t in redacted_history if not t.pinned]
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
            candidate.append(tail_user)
            if self._count_tokens(candidate) <= self.max_tokens:
                return candidate, summary
            stale.append(recent.pop(0))

        remaining = self.max_tokens - mandatory_tokens
        fitted_summary = self._fit_summary(self._build_summary(stale), remaining)
        final_messages = list(base_messages)
        if fitted_summary:
            final_messages.append({"role": "system", "content": fitted_summary})
        final_messages.append(tail_user)
        return final_messages, fitted_summary

    def process(
        self,
        llm: ChatLLMProtocol,
        *,
        request_id: str,
        timestamp_iso: str,
        user_query: str,
        history: Sequence[Turn] = (),
        pinned_facts: Sequence[str] = (),
    ) -> EngineResult:
        messages, summary = self._assemble_messages(
            request_id=request_id,
            timestamp_iso=timestamp_iso,
            user_query=user_query,
            history=history,
            pinned_facts=pinned_facts,
        )

        call_messages = list(messages)
        last_error: ValidationError | None = None
        for attempt in range(self.max_repairs + 1):
            self.tracker.record(call_messages)
            raw = llm.complete(call_messages, temperature=0.0)
            try:
                decision = TicketDecision.model_validate_json(raw)
                return EngineResult(
                    decision=decision,
                    repair_attempts=attempt,
                    messages=messages,
                    compacted_summary=summary,
                    cache_metrics=self.tracker.snapshot(),
                )
            except ValidationError as exc:
                last_error = exc
                call_messages.append({"role": "assistant", "content": raw})
                call_messages.append(
                    {
                        "role": "user",
                        "content": f"Validation error: {exc}. Return valid TicketDecision JSON.",
                    }
                )

        raise RepairExhaustedError(
            f"Failed to validate TicketDecision after {self.max_repairs} repairs: {last_error}"
        )
