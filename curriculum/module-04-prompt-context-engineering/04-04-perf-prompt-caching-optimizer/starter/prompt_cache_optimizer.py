from __future__ import annotations

import json
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class PromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    timestamp_iso: str
    user_tier: str
    system_instructions: str
    tools: list[dict[str, Any]]
    few_shot_examples: list[str]
    user_query: str


class CacheMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_requests: int
    total_input_tokens: int
    cached_tokens: int
    uncached_tokens: int
    cache_hit_rate: float
    total_cost_usd: Decimal


class PrefixCacheSimulator:
    """Simulates provider prefix KV-cache hits across a sequence of prompt messages."""

    UNCACHED_PER_1K = Decimal("0.003")
    CACHED_PER_1K = Decimal("0.0003")

    def __init__(self, min_prefix_tokens: int = 8) -> None:
        self.min_prefix_tokens = min_prefix_tokens
        self._seen_prefixes: list[list[str]] = []

    @staticmethod
    def _tokenize(messages: Sequence[dict[str, str]]) -> list[str]:
        return [f"{m['role']}:{tok}" for m in messages for tok in m["content"].split()]

    def evaluate(self, batches: Sequence[Sequence[dict[str, str]]]) -> CacheMetrics:
        total_tokens = 0
        cached_tokens = 0
        for messages in batches:
            tokens = self._tokenize(messages)
            total_tokens += len(tokens)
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
                cached_tokens += best_lcp
            self._seen_prefixes.append(tokens)

        uncached_tokens = total_tokens - cached_tokens
        hit_rate = (cached_tokens / total_tokens) if total_tokens > 0 else 0.0
        cost = (
            Decimal(uncached_tokens) / Decimal(1000) * self.UNCACHED_PER_1K
            + Decimal(cached_tokens) / Decimal(1000) * self.CACHED_PER_1K
        ).quantize(Decimal("0.000001"))
        return CacheMetrics(
            total_requests=len(batches),
            total_input_tokens=total_tokens,
            cached_tokens=cached_tokens,
            uncached_tokens=uncached_tokens,
            cache_hit_rate=hit_rate,
            total_cost_usd=cost,
        )


def canonicalize_tools(tools: Sequence[dict[str, Any]]) -> str:
    """Serialize tool definitions deterministically (sorted by name and JSON keys)."""
    return json.dumps(list(tools))


def build_prompt_messages(req: PromptRequest) -> list[dict[str, str]]:
    """Build prompt messages.

    Optimize this layout so static instructions, canonicalized tools, and
    few-shot examples form an invariant system prefix, while volatile fields
    (timestamp_iso, request_id, user_tier, user_query) live in the trailing
    user message.
    """
    examples_block = "\n".join(req.few_shot_examples)
    system_content = (
        f"Timestamp: {req.timestamp_iso} Request: {req.request_id} Tier: {req.user_tier}\n"
        f"{req.system_instructions}\n"
        f"TOOLS: {canonicalize_tools(req.tools)}\n"
        f"EXAMPLES:\n{examples_block}"
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": req.user_query},
    ]
