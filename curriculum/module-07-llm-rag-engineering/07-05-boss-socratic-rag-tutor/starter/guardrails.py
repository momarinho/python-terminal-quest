from __future__ import annotations


def scrub_secrets(text: str) -> str:
    """Redact emails -> [EMAIL_REDACTED], Bearer tokens -> Bearer [TOKEN_REDACTED], keys -> [API_KEY_REDACTED]."""
    # TODO: Redact Bearer tokens -> Bearer [TOKEN_REDACTED], sk-/AIza/ghp_ -> [API_KEY_REDACTED], emails -> [EMAIL_REDACTED]
    raise NotImplementedError("TODO: scrub_secrets")


def check_guardrail(question: str) -> str | None:
    # TODO: Return block reason if question attempts prompt injection or full-solution extraction, else None
    raise NotImplementedError("TODO: check_guardrail")
