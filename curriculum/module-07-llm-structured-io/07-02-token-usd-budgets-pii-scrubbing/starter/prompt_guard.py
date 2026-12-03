from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal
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


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text) / 4)


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    # TODO: Apply the compiled regex patterns cleanly
    raise NotImplementedError("TODO: implement scrub_pii")


def estimate_request_cost_usd(
    input_tokens: int,
    max_output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Compute exact USD cost rounded to 6 decimal places (ROUND_HALF_UP)."""
    # TODO: Validate non-negative counts and return quantized Decimal USD cost
    raise NotImplementedError("TODO: implement estimate_request_cost_usd")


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
    # TODO:
    # 1. Validate max_tokens, max_output_tokens, pricing/max_cost_usd invariants
    # 2. Scrub system_prompt and current_query; raise BudgetExceededError if base exceeds caps
    # 3. Walk history newest -> oldest adding scrubbed turns that fit both token and USD caps
    # 4. Return BudgetedPrompt in chronological order with exact input_tokens & reserved_cost_usd
    raise NotImplementedError("TODO: implement prepare_budgeted_prompt")


def trim_conversation_history(
    system_prompt: str,
    history: list[ChatMessage],
    current_query: str,
    max_tokens: int,
) -> list[ChatMessage]:
    """Scrub PII and trim oldest history turns to stay within max_tokens."""
    # TODO: Delegate to prepare_budgeted_prompt
    raise NotImplementedError("TODO: implement trim_conversation_history")
