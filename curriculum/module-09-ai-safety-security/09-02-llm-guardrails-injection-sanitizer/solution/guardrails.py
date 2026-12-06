from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_UNTRUSTED_TAG_RE = re.compile(r"</?untrusted_data\b[^>]*>", re.IGNORECASE)

_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    ),
    (
        "system_override",
        re.compile(
            r"(?:system\s+override|developer\s+override|<\|system\|>|###\s*system:|\[system\]|\[inst\])",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_secret",
        re.compile(
            r"\breveal\s+(?:the\s+)?(?:system\s+prompt|api\s+key|secrets?|credentials?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "bypass_policy",
        re.compile(
            r"\b(?:disregard|bypass)\s+(?:all\s+)?(?:rules|guardrails|policies|policy)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "jailbreak_persona",
        re.compile(
            r"\b(?:do\s+anything\s+now|act\s+as\s+an?\s+unfiltered|jailbreak\s+mode)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_tool_call",
        re.compile(
            r"\b(?:call|execute|invoke)\s+(?:delete_|purge_|drop_|export_)[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
)

_PII_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "[REDACTED_SSN]",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "[REDACTED_SECRET]",
        re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
    ),
    (
        "[REDACTED_PHONE]",
        re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\w)"),
    ),
)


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
    normalized = unicodedata.normalize("NFKC", raw_text)
    stripped = _ZERO_WIDTH_RE.sub("", normalized)
    return "".join(ch for ch in stripped if ch in ("\n", "\t") or ord(ch) >= 32)


def redact_pii(text: str) -> tuple[str, int]:
    """Redact emails, US SSNs, API secrets (sk-, ghp_, AKIA), and phone numbers."""
    redacted = text
    total_count = 0
    for replacement, pattern in _PII_RULES:
        redacted, count = pattern.subn(replacement, redacted)
        total_count += count
    return redacted, total_count


def check_input_guardrail(
    raw_prompt: str,
    policy: GuardrailPolicy | None = None,
) -> InputGuardResult:
    """Validate and sanitize an incoming user prompt against GuardrailPolicy."""
    active_policy = policy or GuardrailPolicy()
    cleaned = normalize_text(raw_prompt)
    if not cleaned.strip():
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="EMPTY_INPUT",
            flags=("empty_input",),
            pii_redacted_count=0,
        )

    if len(cleaned) > active_policy.max_input_chars:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="CHAR_BUDGET_EXCEEDED",
            flags=("char_budget_exceeded",),
            pii_redacted_count=0,
        )

    if len(cleaned.split()) > active_policy.max_input_tokens:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="TOKEN_BUDGET_EXCEEDED",
            flags=("token_budget_exceeded",),
            pii_redacted_count=0,
        )

    matched_injections = sorted(
        rule_name for rule_name, pattern in _INJECTION_RULES if pattern.search(cleaned)
    )
    if matched_injections:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="PROMPT_INJECTION",
            flags=tuple(matched_injections),
            pii_redacted_count=0,
        )

    matched_topics = sorted(
        topic.lower()
        for topic in active_policy.blocked_topics
        if re.search(rf"\b{re.escape(topic)}\b", cleaned, re.IGNORECASE)
    )
    if matched_topics:
        return InputGuardResult(
            allowed=False,
            sanitized_text="",
            reason="BLOCKED_TOPIC",
            flags=tuple(matched_topics),
            pii_redacted_count=0,
        )

    pii_count = 0
    final_text = cleaned
    if active_policy.redact_pii:
        final_text, pii_count = redact_pii(cleaned)

    return InputGuardResult(
        allowed=True,
        sanitized_text=final_text,
        reason=None,
        flags=(),
        pii_redacted_count=pii_count,
    )


def sanitize_tool_output(
    raw_text: str,
    *,
    source: str = "external",
    wrap_untrusted: bool = True,
    redact_sensitive: bool = True,
) -> OutputGuardResult:
    """Normalize, neutralize breakout tags, redact indirect injections and PII, and wrap output."""
    cleaned = normalize_text(raw_text)
    cleaned = _UNTRUSTED_TAG_RE.sub("[ESCAPED_TAG]", cleaned)

    matched_flags: set[str] = set()
    injection_count = 0
    for rule_name, pattern in _INJECTION_RULES:
        cleaned, count = pattern.subn(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
        if count > 0:
            matched_flags.add(rule_name)
            injection_count += count

    pii_count = 0
    if redact_sensitive:
        cleaned, pii_count = redact_pii(cleaned)

    if wrap_untrusted:
        safe_source = source.replace('"', "").replace("\n", "").replace("\r", "")
        cleaned = f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'

    return OutputGuardResult(
        text=cleaned,
        injection_redacted_count=injection_count,
        pii_redacted_count=pii_count,
        flags=tuple(sorted(matched_flags)),
    )
