from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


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
    raise NotImplementedError("Implement redact_pii")


def canonicalize_tools(tools: Sequence[dict[str, Any]]) -> str:
    """Sort tools by 'name' and serialize with sort_keys=True and compact separators."""
    raise NotImplementedError("Implement canonicalize_tools")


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
    """Cache-aware context compaction + bounded structured extraction engine.

    Contract:
    - __init__(system_instructions, tools, few_shot_examples, max_tokens,
               *, recent_turns_to_keep=2, max_repairs=2):
      Validate max_tokens >= 1, recent_turns_to_keep >= 0, max_repairs >= 0.
    - process(llm, *, request_id, timestamp_iso, user_query, history=(), pinned_facts=())
      -> EngineResult:
      1. Redact PII in pinned_facts, history turn contents, and user_query.
      2. Build static system message first (system_instructions + canonicalized tools
         + few_shot_examples), followed by optional PINNED_FACTS system message.
      3. Build volatile trailing user message with request_id, timestamp_iso, and
         redacted user_query.
      4. Raise ContextBudgetError if mandatory base + user message exceed max_tokens.
      5. Compact non-pinned history (keep up to recent_turns_to_keep verbatim; summarize
         stale turns as "[COMPACTED_HISTORY] role: content[:60] | ...") so total
         word-count tokens <= max_tokens.
      6. Call llm.complete(messages, temperature=0.0) and validate TicketDecision;
         on ValidationError, append repair turn to tail up to max_repairs times,
         recording every call in PrefixCacheTracker.
      7. Raise RepairExhaustedError if all attempts fail.
    """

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
        raise NotImplementedError("Implement ContextExtractionEngine.__init__")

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
        raise NotImplementedError("Implement ContextExtractionEngine.process")
