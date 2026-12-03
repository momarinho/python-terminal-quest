## Fast-Track: Frozen `dataclass`, `typing.Protocol` & Chained Exceptions

Modern Python prefers lightweight immutable `@dataclass(frozen=True, slots=True)` records and structural `Protocol` typing over deep inheritance trees.

### Contract (`events.py`)
1. **`DispatchError(RuntimeError)`:** domain exception raised when event validation or publishing fails.
2. **`AuditEvent`:** `@dataclass(frozen=True, slots=True)` with `event_id: str`, `amount: Decimal`, `tags: tuple[str, ...] = ()`. In `__post_init__`, raise `DispatchError` if `not self.event_id.strip()` or `self.amount <= 0`.
3. **`PublisherProtocol(Protocol)`:** structural protocol defining `publish(self, topic: str, payload: dict[str, object]) -> str`.
4. **`publish_audit_event(publisher: PublisherProtocol, event_id: str, amount_str: str, tags: list[str] | None = None) -> tuple[AuditEvent, str]`:**
   * Parse `Decimal(amount_str)` inside `try/except (InvalidOperation, TypeError, ValueError) as exc:`, chaining `raise DispatchError(...) from exc`.
   * Construct `AuditEvent(event_id=event_id.strip(), amount=amount, tags=tuple(tags or ()))`.
   * Call `publisher.publish("audit.events", {"event_id": event.event_id, "amount": str(event.amount), "tags": list(event.tags)})`; if `publisher.publish` raises `Exception`, chain `raise DispatchError(...) from exc`.
   * Return `(event, receipt_id)`.
