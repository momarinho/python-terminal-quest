from dataclasses import FrozenInstanceError
from decimal import Decimal, InvalidOperation

import pytest
from events import AuditEvent, DispatchError, publish_audit_event


class FakePublisher:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[tuple[str, dict[str, object]]] = []

    def publish(self, topic: str, payload: dict[str, object]) -> str:
        if self.fail:
            raise ConnectionError("broker down")
        self.sent.append((topic, payload))
        return "msg-1"


def test_frozen_slots_dataclass_and_protocol_publish() -> None:
    pub = FakePublisher()
    event, receipt = publish_audit_event(pub, " evt-1 ", "49.90", ["fast"])
    assert receipt == "msg-1"
    assert isinstance(event, AuditEvent)
    assert event.event_id == "evt-1"
    assert event.amount == Decimal("49.90")
    assert event.tags == ("fast",)
    assert pub.sent == [
        ("audit.events", {"event_id": "evt-1", "amount": "49.90", "tags": ["fast"]})
    ]

    with pytest.raises(FrozenInstanceError):
        event.event_id = "mutated"  # type: ignore[misc]


def test_validation_and_exception_chaining() -> None:
    with pytest.raises(DispatchError) as parse_exc:
        publish_audit_event(FakePublisher(), "evt-2", "bad")
    assert isinstance(parse_exc.value.__cause__, InvalidOperation)

    with pytest.raises(DispatchError):
        publish_audit_event(FakePublisher(), " ", "10.00")

    with pytest.raises(DispatchError) as broker_exc:
        publish_audit_event(FakePublisher(fail=True), "evt-3", "10.00")
    assert isinstance(broker_exc.value.__cause__, ConnectionError)
