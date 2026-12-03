from __future__ import annotations

import sqlite3
import threading

import pytest
from breaker import CircuitBreaker, CircuitOpenError
from engine import ResilientRelayEngine
from idempotency import EmptyIdempotencyKeyError, IdempotencyConflictError
from outbox import init_engine_schema


class ControlledTransport:
    def __init__(self) -> None:
        self.fail_mode = False
        self.delivered: list[str] = []

    def send(self, event_id: str, event_type: str, payload: dict[str, object]) -> None:
        if payload.get("poison"):
            raise ValueError("poison payload")
        if self.fail_mode:
            raise ConnectionError("downstream unavailable")
        self.delivered.append(event_id)


def test_idempotent_submission_replay_conflict_and_blank_key() -> None:
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    engine = ResilientRelayEngine(conn, transport, CircuitBreaker())

    r1 = engine.submit_command("cmd-1", "OrderPaid", {"order_id": 10})
    r2 = engine.submit_command("cmd-1", "OrderPaid", {"order_id": 10})
    assert r1.event_id == "evt-cmd-1"
    assert r2.event_id == r1.event_id
    assert r1.replayed is False
    assert r2.replayed is True

    with pytest.raises(IdempotencyConflictError):
        engine.submit_command("cmd-1", "OrderPaid", {"order_id": 99})

    with pytest.raises(EmptyIdempotencyKeyError):
        engine.submit_command("   ", "OrderPaid", {"order_id": 10})

    assert conn.execute("SELECT COUNT(*) FROM outbox_events").fetchone()[0] == 1


def test_circuit_breaker_fast_fail_preserves_dlq_retry_budget_then_recovers() -> None:
    now = 0.0
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    transport.fail_mode = True
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=10.0, clock=lambda: now)
    engine = ResilientRelayEngine(conn, transport, breaker, max_attempts=3)

    for idx in range(3):
        engine.submit_command(f"k-{idx}", "PayoutSent", {"seq": idx})

    rep1 = engine.dispatch_pending()
    assert (rep1.published, rep1.retried, rep1.skipped_circuit_open, rep1.stopped_early) == (
        0,
        2,
        1,
        False,
    )
    assert breaker.state == "OPEN"

    k2_row = conn.execute("SELECT attempts, status FROM outbox_events WHERE id = 'evt-k-2'").fetchone()
    assert k2_row["attempts"] == 0
    assert k2_row["status"] == "PENDING"

    transport.fail_mode = False
    now += 11.0
    rep2 = engine.dispatch_pending()
    assert rep2.published == 3
    assert breaker.state == "CLOSED"


def test_breaker_releases_lock_before_io() -> None:
    now = 0.0
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=5.0, half_open_max_calls=1, clock=lambda: now)
    with pytest.raises(OSError):
        cb.call(lambda: (_ for _ in ()).throw(OSError("boom")))
    now = 5.0

    entered = threading.Event()
    release = threading.Event()

    def probe() -> str:
        entered.set()
        assert release.wait(timeout=2.0)
        return "ok"

    results: list[str] = []
    t = threading.Thread(target=lambda: results.append(cb.call(probe)))
    t.start()
    assert entered.wait(timeout=1.0)
    assert cb.state == "HALF_OPEN"
    with pytest.raises(CircuitOpenError):
        cb.call(lambda: "blocked")
    release.set()
    t.join(timeout=2.0)
    assert results == ["ok"]
    assert cb.state == "CLOSED"


def test_poison_message_moves_to_dead_letter_after_max_attempts() -> None:
    now = 0.0
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    breaker = CircuitBreaker(failure_threshold=10, recovery_timeout=5.0, clock=lambda: now)
    engine = ResilientRelayEngine(conn, transport, breaker, max_attempts=2)

    engine.submit_command("bad-1", "OrderPaid", {"poison": True})
    rep1 = engine.dispatch_pending()
    assert rep1.retried == 1
    assert rep1.dead_lettered == 0

    rep2 = engine.dispatch_pending()
    assert rep2.dead_lettered == 1

    row = conn.execute(
        "SELECT status, attempts, last_error FROM outbox_events WHERE id = 'evt-bad-1'"
    ).fetchone()
    assert row["status"] == "DEAD_LETTER"
    assert row["attempts"] == 2
    assert "poison" in row["last_error"]


def test_graceful_shutdown_drains_in_flight_event_and_closes_once() -> None:
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    close_calls = 0

    def on_close() -> None:
        nonlocal close_calls
        close_calls += 1

    class ShutdownTriggerTransport:
        def __init__(self) -> None:
            self.delivered: list[str] = []
            self.engine_ref: ResilientRelayEngine | None = None

        def send(self, event_id: str, event_type: str, payload: dict[str, object]) -> None:
            self.delivered.append(event_id)
            if event_id == "evt-s-0" and self.engine_ref is not None:
                self.engine_ref.request_shutdown()

    transport = ShutdownTriggerTransport()
    with ResilientRelayEngine(
        conn, transport, CircuitBreaker(), max_attempts=3, on_close=on_close
    ) as engine:
        transport.engine_ref = engine
        engine.submit_command("s-0", "InvoiceIssued", {"seq": 0})
        engine.submit_command("s-1", "InvoiceIssued", {"seq": 1})
        engine.submit_command("s-2", "InvoiceIssued", {"seq": 2})

        rep = engine.dispatch_pending()
        assert rep.published == 1
        assert rep.stopped_early is True
        assert engine.is_shutting_down is True
        assert transport.delivered == ["evt-s-0"]

    # Context exit + redundant close() only invoke on_close once
    engine.close()
    assert engine.is_closed is True
    assert close_calls == 1

    s0 = conn.execute("SELECT status FROM outbox_events WHERE id = 'evt-s-0'").fetchone()
    s1 = conn.execute("SELECT status, attempts FROM outbox_events WHERE id = 'evt-s-1'").fetchone()
    s2 = conn.execute("SELECT status, attempts FROM outbox_events WHERE id = 'evt-s-2'").fetchone()
    assert s0["status"] == "PUBLISHED"
    assert s1["status"] == "PENDING"
    assert s1["attempts"] == 0
    assert s2["status"] == "PENDING"
    assert s2["attempts"] == 0
