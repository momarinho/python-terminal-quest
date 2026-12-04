from __future__ import annotations

import json
import os
import signal
import sqlite3
import threading
import time

import pytest
from breaker import CircuitBreaker, CircuitOpenError
from engine import ResilientRelayEngine, sign_webhook_payload
from idempotency import EmptyIdempotencyKeyError, IdempotencyConflictError
from outbox import init_engine_schema


class ControlledTransport:
    def __init__(self) -> None:
        self.fail_mode = False
        self.delivered: list[str] = []
        self.headers_by_event: dict[str, dict[str, str]] = {}

    def send(
        self,
        event_id: str,
        event_type: str,
        payload: dict[str, object],
        headers: dict[str, str],
    ) -> None:
        self.headers_by_event[event_id] = dict(headers)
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


def test_outbound_hmac_signing_headers_are_verifiable() -> None:
    now = 1_700_000_250.0
    secret = b"whsec_boss_relay"
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    engine = ResilientRelayEngine(
        conn,
        transport,
        CircuitBreaker(),
        signing_secret=secret,
        clock=lambda: now,
    )

    payload: dict[str, object] = {"amount": 4900, "order_id": "ord-7"}
    engine.submit_command("sig-1", "OrderPaid", payload)
    rep = engine.dispatch_pending()
    assert rep.published == 1

    headers = transport.headers_by_event["evt-sig-1"]
    assert headers["X-Event-Id"] == "evt-sig-1"
    assert headers["X-Event-Type"] == "OrderPaid"
    assert headers["X-Webhook-Timestamp"] == "1700000250"

    canonical_body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected_sig = sign_webhook_payload(secret, 1_700_000_250, canonical_body)
    assert headers["X-Webhook-Signature"] == expected_sig


def test_circuit_breaker_fast_fail_preserves_dlq_retry_budget_then_recovers() -> None:
    now = 0.0
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    transport.fail_mode = True
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=10.0, clock=lambda: now)
    engine = ResilientRelayEngine(
        conn,
        transport,
        breaker,
        max_attempts=3,
        clock=lambda: now,
    )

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

    k2_row = conn.execute(
        "SELECT attempts, status, next_retry_at FROM outbox_events WHERE id = 'evt-k-2'"
    ).fetchone()
    assert k2_row["attempts"] == 0
    assert k2_row["status"] == "PENDING"
    assert k2_row["next_retry_at"] == 0.0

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


def test_jittered_backoff_next_retry_gating_and_dead_letter() -> None:
    now = 100.0
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    transport = ControlledTransport()
    breaker = CircuitBreaker(failure_threshold=10, recovery_timeout=5.0, clock=lambda: now)
    engine = ResilientRelayEngine(
        conn,
        transport,
        breaker,
        max_attempts=2,
        base_backoff=0.5,
        cap_backoff=4.0,
        jitter_fn=lambda upper: upper * 0.5,
        clock=lambda: now,
    )

    engine.submit_command("bad-1", "OrderPaid", {"poison": True})
    rep1 = engine.dispatch_pending()
    assert rep1.retried == 1
    assert rep1.dead_lettered == 0

    row1 = conn.execute(
        "SELECT status, attempts, next_retry_at FROM outbox_events WHERE id = 'evt-bad-1'"
    ).fetchone()
    assert row1["status"] == "PENDING"
    assert row1["attempts"] == 1
    assert row1["next_retry_at"] == pytest.approx(100.25)

    # Dispatching before next_retry_at skips the cooling-down row
    now = 100.10
    rep_early = engine.dispatch_pending()
    assert (rep_early.published, rep_early.retried, rep_early.dead_lettered) == (0, 0, 0)

    # Once clock reaches next_retry_at, second failure quarantines to DEAD_LETTER
    now = 100.25
    rep2 = engine.dispatch_pending()
    assert rep2.dead_lettered == 1

    row2 = conn.execute(
        "SELECT status, attempts, last_error FROM outbox_events WHERE id = 'evt-bad-1'"
    ).fetchone()
    assert row2["status"] == "DEAD_LETTER"
    assert row2["attempts"] == 2
    assert "poison" in row2["last_error"]


def test_signal_triggered_graceful_drain_and_single_close() -> None:
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    close_calls = 0

    def on_close() -> None:
        nonlocal close_calls
        close_calls += 1

    started_zero = threading.Event()

    class SignalShutdownTransport:
        def __init__(self) -> None:
            self.delivered: list[str] = []

        def send(
            self,
            event_id: str,
            event_type: str,
            payload: dict[str, object],
            headers: dict[str, str],
        ) -> None:
            if event_id == "evt-s-0":
                started_zero.set()
                time.sleep(0.03)
            self.delivered.append(event_id)

    transport = SignalShutdownTransport()
    prev_handler = signal.getsignal(signal.SIGUSR1)

    with ResilientRelayEngine(
        conn,
        transport,
        CircuitBreaker(),
        max_attempts=3,
        on_close=on_close,
        drain_timeout_sec=0.25,
    ) as engine:
        engine.install_signal_handlers(signal.SIGUSR1)
        engine.submit_command("s-0", "InvoiceIssued", {"seq": 0})
        engine.submit_command("s-1", "InvoiceIssued", {"seq": 1})
        engine.submit_command("s-2", "InvoiceIssued", {"seq": 2})

        def _send_sig() -> None:
            started_zero.wait(timeout=1.0)
            os.kill(os.getpid(), signal.SIGUSR1)

        threading.Thread(target=_send_sig, daemon=True).start()
        try:
            rep = engine.dispatch_pending()
        finally:
            signal.signal(signal.SIGUSR1, prev_handler)

        assert rep.published == 1
        assert rep.stopped_early is True
        assert rep.drain_timed_out == 0
        assert engine.is_shutting_down is True
        assert transport.delivered == ["evt-s-0"]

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


def test_drain_timeout_leaves_slow_event_pending_without_hanging() -> None:
    conn = sqlite3.connect(":memory:")
    init_engine_schema(conn)
    started = threading.Event()

    class SlowTransport:
        def send(
            self,
            event_id: str,
            event_type: str,
            payload: dict[str, object],
            headers: dict[str, str],
        ) -> None:
            started.set()
            time.sleep(0.40)

    engine = ResilientRelayEngine(
        conn,
        SlowTransport(),
        CircuitBreaker(),
        drain_timeout_sec=0.03,
    )
    engine.submit_command("slow-0", "InvoiceIssued", {"seq": 0})
    engine.submit_command("queued-1", "InvoiceIssued", {"seq": 1})

    def _trigger_stop() -> None:
        started.wait(timeout=1.0)
        engine.request_shutdown()

    threading.Thread(target=_trigger_stop, daemon=True).start()
    t0 = time.monotonic()
    rep = engine.dispatch_pending()
    elapsed = time.monotonic() - t0

    assert elapsed < 0.25
    assert rep.published == 0
    assert rep.stopped_early is True
    assert rep.drain_timed_out == 1

    slow_row = conn.execute(
        "SELECT status, attempts FROM outbox_events WHERE id = 'evt-slow-0'"
    ).fetchone()
    next_row = conn.execute(
        "SELECT status, attempts FROM outbox_events WHERE id = 'evt-queued-1'"
    ).fetchone()
    assert slow_row["status"] == "PENDING"
    assert slow_row["attempts"] == 0
    assert next_row["status"] == "PENDING"
    assert next_row["attempts"] == 0
