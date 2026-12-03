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


class BudgetExceededError(ValueError):
    """Raised when prompt tokens or request cost exceed configured caps."""


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GOV_ID_RE = re.compile(r"\b(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{3}-\d{2}-\d{4})\b")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"\b(?:sk-|AIza|ghp_)[A-Za-z0-9_-]{8,}\b")


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


def scrub_pii(text: str) -> str:
    """Redact Bearer tokens, API keys, emails, and CPF/SSN government IDs."""
    # TODO: Implement redaction rules
    raise NotImplementedError("TODO: scrub_pii")


def calculate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    pricing: ModelPricing,
) -> Decimal:
    """Calculate exact USD cost quantized to 6 decimal places (ROUND_HALF_UP)."""
    # TODO: Implement Decimal cost accounting
    raise NotImplementedError("TODO: calculate_cost_usd")


def trim_and_scrub_messages(
    system_prompt: str,
    history: list[ChatMessage],
    current_query: str,
    max_input_tokens: int,
) -> tuple[list[ChatMessage], int]:
    """Scrub system, history, and query, then trim oldest turns within max_input_tokens."""
    # TODO: Scrub all segments first, reserve system + query, fill newest -> oldest
    raise NotImplementedError("TODO: trim_and_scrub_messages")
