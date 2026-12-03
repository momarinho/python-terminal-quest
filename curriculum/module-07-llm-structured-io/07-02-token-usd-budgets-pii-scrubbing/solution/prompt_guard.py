from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ModelPricing:
    input_per_1k: Decimal
    output_per_1k: Decimal


@dataclass(frozen=True)
class BudgetedPrompt:
    messages: list[ChatMessage]
    input_tokens: int
    reserved_cost_usd: Decimal


class BudgetExceededError(ValueError):
    """Raised when mandatory prompt components exceed token or USD limits."""


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GOV_ID_RE = re.compile(r"\b(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{3}-\d{2}-\d{4})\b")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:sk-|AIza|ghp_)[A-Za-z0-9_-]{8,}\b")
_USD_QUANT = Decimal("0.000001")


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text) / 4)


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    cleaned = _BEARER_RE.sub("Bearer [TOKEN_REDACTED]", text)
    cleaned = _API_KEY_RE.sub("[API_KEY_REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _GOV_ID_RE.sub("[GOV_ID_REDACTED]", cleaned)
    return cleaned


def estimate_request_cost_usd(
    input_tokens: int,
    max_output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Compute exact USD cost rounded to 6 decimal places (ROUND_HALF_UP)."""
    if input_tokens < 0 or max_output_tokens < 0:
        raise ValueError("Token counts must be non-negative")
    total = (
        Decimal(input_tokens) * pricing.input_per_1k
        + Decimal(max_output_tokens) * pricing.output_per_1k
    ) / Decimal(1000)
    return total.quantize(_USD_QUANT, rounding=ROUND_HALF_UP)


def prepare_budgeted_prompt(
    system_prompt: str,
    history: list[ChatMessage],
    current_query: str,
    max_tokens: int,
    *,
    pricing: ModelPricing | None = None,
    max_cost_usd: Decimal | None = None,
    max_output_tokens: int = 0,
) -> BudgetedPrompt:
    """Scrub all inputs and trim oldest history turns within token and USD budgets."""
    if max_tokens < 0 or max_output_tokens < 0:
        raise ValueError("max_tokens and max_output_tokens must be non-negative")
    if max_cost_usd is not None:
        if pricing is None:
            raise ValueError("pricing is required when max_cost_usd is set")
        if max_cost_usd < Decimal("0"):
            raise ValueError("max_cost_usd must be non-negative")

    clean_system = scrub_pii(system_prompt)
    clean_query = scrub_pii(current_query)
    running_tokens = estimate_tokens(clean_system) + estimate_tokens(clean_query)

    if running_tokens > max_tokens:
        raise BudgetExceededError(
            f"System prompt + current query ({running_tokens} tokens) exceed budget ({max_tokens})"
        )

    if max_cost_usd is not None and pricing is not None:
        base_cost = estimate_request_cost_usd(running_tokens, max_output_tokens, pricing)
        if base_cost > max_cost_usd:
            raise BudgetExceededError(
                f"Mandatory prompt cost ${base_cost} exceeds USD cap ${max_cost_usd}"
            )

    kept_reversed: list[ChatMessage] = []
    for msg in reversed(history):
        clean_msg = ChatMessage(role=msg.role, content=scrub_pii(msg.content))
        turn_tokens = estimate_tokens(clean_msg.content)
        candidate_tokens = running_tokens + turn_tokens
        if candidate_tokens > max_tokens:
            continue
        if max_cost_usd is not None and pricing is not None:
            candidate_cost = estimate_request_cost_usd(
                candidate_tokens, max_output_tokens, pricing
            )
            if candidate_cost > max_cost_usd:
                continue
        kept_reversed.append(clean_msg)
        running_tokens = candidate_tokens

    kept = list(reversed(kept_reversed))
    messages = [
        ChatMessage(role="system", content=clean_system),
        *kept,
        ChatMessage(role="user", content=clean_query),
    ]
    reserved_cost = (
        estimate_request_cost_usd(running_tokens, max_output_tokens, pricing)
        if pricing is not None
        else Decimal("0.000000")
    )
    return BudgetedPrompt(
        messages=messages,
        input_tokens=running_tokens,
        reserved_cost_usd=reserved_cost,
    )


def trim_conversation_history(
    system_prompt: str,
    history: list[ChatMessage],
    current_query: str,
    max_tokens: int,
) -> list[ChatMessage]:
    """Scrub PII and trim oldest history turns to stay within max_tokens."""
    return prepare_budgeted_prompt(
        system_prompt,
        history,
        current_query,
        max_tokens,
    ).messages
