from __future__ import annotations


class EmptyIdempotencyKeyError(ValueError):
    """Raised when an idempotency key is empty or whitespace-only."""


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with a different payload fingerprint."""


def fingerprint_command(event_type: str, payload: dict[str, object]) -> str:
    """Return canonical SHA-256 hex digest for (event_type, payload)."""
    # TODO: Serialize {"event_type": event_type, "payload": payload} with sort_keys=True, separators=(",", ":")
    raise NotImplementedError("TODO: implement fingerprint_command")
