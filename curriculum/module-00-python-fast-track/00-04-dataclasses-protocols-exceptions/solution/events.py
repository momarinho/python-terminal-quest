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

    def __post_init__(self) -> None:
        if not self.event_id.strip():
            raise DispatchError("event_id must not be blank")
        if self.amount <= 0:
            raise DispatchError(f"amount must be positive, got {self.amount}")


class PublisherProtocol(Protocol):
    def publish(self, topic: str, payload: dict[str, object]) -> str: ...


def publish_audit_event(
    publisher: PublisherProtocol,
    event_id: str,
    amount_str: str,
    tags: list[str] | None = None,
) -> tuple[AuditEvent, str]:
    """Validate, construct immutable AuditEvent, and publish via Protocol port."""
    try:
        amount = Decimal(amount_str)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise DispatchError(f"Invalid amount: {amount_str!r}") from exc

    event = AuditEvent(
        event_id=event_id.strip(),
        amount=amount,
        tags=tuple(tags or ()),
    )

    payload: dict[str, object] = {
        "event_id": event.event_id,
        "amount": str(event.amount),
        "tags": list(event.tags),
    }
    try:
        receipt = publisher.publish("audit.events", payload)
    except Exception as exc:
        raise DispatchError(f"Publish failed for {event.event_id}") from exc
    return event, receipt
