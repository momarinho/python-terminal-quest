from __future__ import annotations

import sqlite3

import pytest
from relay import OutboxRelay
from schema import init_outbox_schema
from service import (
    EmptyIdempotencyKeyError,
    IdempotencyConflictError,
    InvoiceOutboxService,
    compute_payload_sha256,
)


class FlakyBroker:
    def __init__(self, fail_until: int = 0) -> None:
        self.fail_until = fail_until
        self.calls = 0
        self.published: list[tuple[str, dict[str, object]]] = []

    def publish(self, event_type: str, payload: dict[str, object]) -> None:
        self.calls += 1
        if self.calls <= self.fail_until:
            raise ConnectionError("broker unreachable")
        self.published.append((event_type, payload))


def test_sha256_fingerprint_is_deterministic_and_normalizes_currency() -> None:
    d1 = compute_payload_sha256("cust-1", 4500, "usd")
    d2 = compute_payload_sha256("cust-1", 4500, "USD")
    d3 = compute_payload_sha256("cust-1", 4501, "USD")
    assert len(d1) == 64
    assert d1 == d2
    assert d1 != d3


def test_idempotent_retry_replays_and_conflict_or_blank_key_rejected() -> None:
    conn = sqlite3.connect(":memory:")
    init_outbox_schema(conn)
    svc = InvoiceOutboxService(conn)

    first = svc.issue_invoice("req-100", "inv-100", "cust-9", 2500, "usd")
    replay = svc.issue_invoice("req-100", "inv-100-retry", "cust-9", 2500, "USD")

    assert first.replayed is False
    assert first.invoice_id == "inv-100"
    assert first.event_id == "evt-inv-100"
    assert replay.replayed is True
    assert replay.invoice_id == "inv-100"
    assert replay.event_id == "evt-inv-100"
    assert conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM outbox_events").fetchone()[0] == 1

    with pytest.raises(IdempotencyConflictError):
        svc.issue_invoice("req-100", "inv-100", "cust-9", 9999, "USD")

    with pytest.raises(EmptyIdempotencyKeyError):
        svc.issue_invoice("   ", "inv-101", "cust-9", 1000)


def test_atomic_rollback_leaves_zero_orphan_outbox_rows() -> None:
    conn = sqlite3.connect(":memory:")
    init_outbox_schema(conn)
    svc = InvoiceOutboxService(conn)

    svc.issue_invoice("req-1", "inv-1", "cust-1", 4500)

    # Different idempotency key colliding on existing invoice_id fails atomically
    with pytest.raises(sqlite3.IntegrityError):
        svc.issue_invoice("req-2", "inv-1", "cust-1", 4500)

    assert conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM outbox_events").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM idempotency_keys").fetchone()[0] == 1


def test_outbox_relay_recovers_after_transient_broker_outage() -> None:
    conn = sqlite3.connect(":memory:")
    init_outbox_schema(conn)
    svc = InvoiceOutboxService(conn)
    svc.issue_invoice("req-10", "inv-10", "cust-1", 1200)
    svc.issue_invoice("req-11", "inv-11", "cust-2", 2400)

    broker = FlakyBroker(fail_until=1)
    relay = OutboxRelay(conn, broker)

    pub1, fail1 = relay.flush_pending()
    assert (pub1, fail1) == (1, 1)

    row10 = conn.execute(
        "SELECT status, attempts, last_error FROM outbox_events WHERE id = 'evt-inv-10'"
    ).fetchone()
    assert row10["status"] == "PENDING"
    assert row10["attempts"] == 1
    assert "unreachable" in row10["last_error"]

    pub2, fail2 = relay.flush_pending()
    assert (pub2, fail2) == (1, 0)
    assert len(broker.published) == 2
