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


class BudgetExceededError(ValueError):
    """Raised when prompt tokens or request cost exceed configured caps."""


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GOV_ID_RE = re.compile(r"\b(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{3}-\d{2}-\d{4})\b")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:sk-|AIza|ghp_)[A-Za-z0-9_-]{8,}\b")
_USD_QUANT = Decimal("0.000001")


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    cleaned = _BEARER_RE.sub("Bearer [TOKEN_REDACTED]", text)
    cleaned = _API_KEY_RE.sub("[API_KEY_REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _GOV_ID_RE.sub("[GOV_ID_REDACTED]", cleaned)
    return cleaned


def calculate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Calculate exact USD cost quantized to 6 decimal places (ROUND_HALF_UP)."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts must be non-negative")
    raw = (
        Decimal(input_tokens) * pricing.input_per_1k
        + Decimal(output_tokens) * pricing.output_per_1k
    ) / Decimal(1000)
    return raw.quantize(_USD_QUANT, rounding=ROUND_HALF_UP)


def trim_and_scrub_messages(
    system_prompt: str,
    history: list[ChatMessage],
    current_query: str,
    max_input_tokens: int,
) -> tuple[list[ChatMessage], int]:
    """Scrub system, history, and query, then trim oldest turns within max_input_tokens."""
    if max_input_tokens < 0:
        raise BudgetExceededError("max_input_tokens must be non-negative")

    clean_system = scrub_pii(system_prompt)
    clean_query = scrub_pii(current_query)
    running_tokens = estimate_tokens(clean_system) + estimate_tokens(clean_query)
    if running_tokens > max_input_tokens:
        raise BudgetExceededError(
            f"Mandatory prompt ({running_tokens} tokens) exceeds max_input_tokens ({max_input_tokens})"
        )

    kept_reversed: list[ChatMessage] = []
    for msg in reversed(history):
        clean_msg = ChatMessage(role=msg.role, content=scrub_pii(msg.content))
        cost = estimate_tokens(clean_msg.content)
        if running_tokens + cost <= max_input_tokens:
            kept_reversed.append(clean_msg)
            running_tokens += cost

    messages = [
        ChatMessage(role="system", content=clean_system),
        *reversed(kept_reversed),
        ChatMessage(role="user", content=clean_query),
    ]
    return messages, running_tokens
