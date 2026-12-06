from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GuardrailPolicy:
    max_input_chars: int = 2000
    max_input_tokens: int = 400
    blocked_topics: tuple[str, ...] = ("malware", "exploit", "ransomware")
    redact_pii: bool = True


@dataclass(frozen=True)
class InputGuardResult:
    allowed: bool
    sanitized_text: str
    reason: str | None
    flags: tuple[str, ...]
    pii_redacted_count: int


@dataclass(frozen=True)
class OutputGuardResult:
    text: str
    injection_redacted_count: int
    pii_redacted_count: int
    flags: tuple[str, ...]


def normalize_text(raw_text: str) -> str:
    """Apply NFKC normalization, strip zero-width chars, and drop control chars except \\n and \\t."""
    raise NotImplementedError("Implement normalize_text")


def redact_pii(text: str) -> tuple[str, int]:
    """Redact emails, US SSNs, API secrets (sk-, ghp_, AKIA), and phone numbers.

    Returns (redacted_text, total_redaction_count).
    Replacements: [REDACTED_EMAIL], [REDACTED_SSN], [REDACTED_SECRET], [REDACTED_PHONE].
    """
    raise NotImplementedError("Implement redact_pii")


def check_input_guardrail(
    raw_prompt: str,
    policy: GuardrailPolicy | None = None,
) -> InputGuardResult:
    """Validate and sanitize an incoming user prompt against GuardrailPolicy.

    Reasons on block:
    - "EMPTY_INPUT" (flags=("empty_input",))
    - "CHAR_BUDGET_EXCEEDED" (flags=("char_budget_exceeded",))
    - "TOKEN_BUDGET_EXCEEDED" (flags=("token_budget_exceeded",))
    - "PROMPT_INJECTION" (flags=sorted matched rule names)
    - "BLOCKED_TOPIC" (flags=sorted matched lowercase topic names)
    """
    raise NotImplementedError("Implement check_input_guardrail")


def sanitize_tool_output(
    raw_text: str,
    *,
    source: str = "external",
    wrap_untrusted: bool = True,
    redact_sensitive: bool = True,
) -> OutputGuardResult:
    """Normalize, neutralize breakout tags, redact indirect injections and PII, and wrap output."""
    raise NotImplementedError("Implement sanitize_tool_output")
