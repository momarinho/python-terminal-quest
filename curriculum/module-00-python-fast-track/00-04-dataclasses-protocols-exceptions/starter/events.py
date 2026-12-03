from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Protocol


class DispatchError(RuntimeError):
    """Raised when an audit event fails validation or publishing."""


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: str
    amount: Decimal
    tags: tuple[str, ...] = ()


class PublisherProtocol(Protocol):
    def publish(self, topic: str, payload: dict[str, object]) -> str: ...


def publish_audit_event(
    publisher: PublisherProtocol,
    event_id: str,
    amount_str: str,
    tags: list[str] | None = None,
) -> tuple[AuditEvent, str]:
    """Validate, construct immutable AuditEvent, and publish via Protocol port."""
    _ = (InvalidOperation, publisher, event_id, amount_str, tags)
    raise NotImplementedError("Implement publish_audit_event")
