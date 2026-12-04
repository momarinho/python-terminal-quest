from __future__ import annotations

import sqlite3

import pytest
from consumer import (
    EventConsumer,
    WebhookIngress,
    compute_backoff_seconds,
    init_consumer_schema,
)
from webhook import WebhookSecurityError, WebhookSignatureVerifier, sign_payload


def _setup_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    init_consumer_schema(conn)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ledger_writes (
            event_id TEXT PRIMARY KEY,
            amount INTEGER NOT NULL
        )
        """
    )
    return conn


def test_webhook_hmac_verification_and_replay_window() -> None:
    now = 1_700_000_100.0
    secret = b"whsec_super_secret"
    verifier = WebhookSignatureVerifier(secret, max_age_seconds=120, clock=lambda: now)

    raw_body = b'{"event_id":"evt-90","event":"payment.succeeded","amount":4900}'
    sig = sign_payload(secret, 1_700_000_050, raw_body)

    parsed = verifier.verify_and_parse("1700000050", sig, raw_body)
    assert parsed["event_id"] == "evt-90"
    assert parsed["amount"] == 4900

    with pytest.raises(WebhookSecurityError):
        verifier.verify_and_parse(
            "1700000050", sig, b'{"event_id":"evt-90","event":"payment.succeeded","amount":999999}'
        )

    with pytest.raises(WebhookSecurityError):
        verifier.verify_and_parse(
            "1699999000", sign_payload(secret, 1_699_999_000, raw_body), raw_body
        )

    # Future timestamps far beyond clock skew are also rejected
    with pytest.raises(WebhookSecurityError):
        verifier.verify_and_parse(
            "1700000500", sign_payload(secret, 1_700_000_500, raw_body), raw_body
        )


def test_bounded_exponential_backoff_with_and_without_jitter() -> None:
    assert compute_backoff_seconds(0, base_seconds=0.5, cap_seconds=4.0) == 0.5
    assert compute_backoff_seconds(1, base_seconds=0.5, cap_seconds=4.0) == 1.0
    assert compute_backoff_seconds(3, base_seconds=0.5, cap_seconds=4.0) == 4.0
    assert compute_backoff_seconds(8, base_seconds=0.5, cap_seconds=4.0) == 4.0

    # Deterministic full-jitter injection + clamping within [0.0, raw_delay]
    assert compute_backoff_seconds(1, base_seconds=0.5, cap_seconds=4.0, jitter_fn=lambda d: d * 0.5) == 0.5
    assert compute_backoff_seconds(2, base_seconds=0.5, cap_seconds=4.0, jitter_fn=lambda d: d * 3.0) == 2.0
    assert compute_backoff_seconds(2, base_seconds=0.5, cap_seconds=4.0, jitter_fn=lambda _d: -1.0) == 0.0

    with pytest.raises(ValueError):
        compute_backoff_seconds(-1)


def test_transactional_dedup_rolls_back_on_failure_and_persists_across_restart() -> None:
    conn = _setup_conn()
    now = 1_700_000_000.0
    calls: list[str] = []

    def handler(db: sqlite3.Connection, event_id: str, payload: dict[str, object]) -> None:
        calls.append(event_id)
        db.execute(
            "INSERT INTO ledger_writes (event_id, amount) VALUES (?, ?)",
            (event_id, int(payload.get("amount", 0))),
        )
        if payload.get("crash_mid_tx"):
            raise RuntimeError("mid-transaction failure")

    consumer = EventConsumer(conn, handler, max_attempts=3, clock=lambda: now)

    # Failure inside handler must roll back BOTH ledger_writes and processed_events
    assert consumer.consume("evt-fail", {"amount": 500, "crash_mid_tx": True}) == "RETRY"
    assert conn.execute("SELECT COUNT(*) FROM ledger_writes WHERE event_id = 'evt-fail'").fetchone()[0] == 0
    assert "evt-fail" not in consumer.processed_ids

    # Success commits both ledger_writes and processed_events atomically
    assert consumer.consume("evt-1", {"amount": 1200}) == "PROCESSED"
    assert conn.execute("SELECT amount FROM ledger_writes WHERE event_id = 'evt-1'").fetchone()[0] == 1200
    assert "evt-1" in consumer.processed_ids

    # Simulate process restart with a fresh EventConsumer against the same SQLite DB
    restarted_consumer = EventConsumer(conn, handler, max_attempts=3, clock=lambda: now)
    assert restarted_consumer.consume("evt-1", {"amount": 1200}) == "DUPLICATE"
    assert calls == ["evt-fail", "evt-1"]


def test_next_retry_at_gating_jittered_backoff_and_non_duplicate_dlq() -> None:
    conn = _setup_conn()
    now = 100.0
    attempts_seen: list[float] = []

    def handler(_db: sqlite3.Connection, event_id: str, payload: dict[str, object]) -> None:
        attempts_seen.append(now)
        if payload.get("poison"):
            raise ValueError(f"invalid schema for {event_id}")

    consumer = EventConsumer(
        conn,
        handler,
        max_attempts=3,
        base_backoff=0.5,
        cap_backoff=2.0,
        jitter_fn=lambda upper: upper * 0.5,
        clock=lambda: now,
    )

    # Attempt 1 at t=100.0 -> delay = 0.5 * 0.5 = 0.25 -> next_retry_at = 100.25
    assert consumer.consume("evt-bad", {"poison": True}) == "RETRY"
    assert consumer.retry_delays["evt-bad"] == [0.25]
    assert consumer.next_retry_at("evt-bad") == pytest.approx(100.25)

    # Early redelivery before next_retry_at is deferred without invoking handler or burning attempt
    now = 100.10
    assert consumer.consume("evt-bad", {"poison": True}) == "RETRY"
    assert len(attempts_seen) == 1

    # Attempt 2 at t=100.25 -> delay = 1.0 * 0.5 = 0.50 -> next_retry_at = 100.75
    now = 100.25
    assert consumer.consume("evt-bad", {"poison": True}) == "RETRY"
    assert consumer.retry_delays["evt-bad"] == [0.25, 0.5]
    assert consumer.next_retry_at("evt-bad") == pytest.approx(100.75)

    # Attempt 3 at t=100.75 reaches max_attempts=3 -> persisted DLQ
    now = 100.75
    assert consumer.consume("evt-bad", {"poison": True}) == "DLQ"
    assert consumer.next_retry_at("evt-bad") is None
    assert len(consumer.dlq) == 1
    assert consumer.dlq[0].event_id == "evt-bad"
    assert consumer.dlq[0].attempts == 3
    assert "invalid schema" in consumer.dlq[0].reason

    # Redelivery after DLQ (even after restart) never duplicates DLQ records or calls handler
    restarted = EventConsumer(conn, handler, max_attempts=3, clock=lambda: now)
    assert restarted.consume("evt-bad", {"poison": True}) == "DLQ"
    assert len(restarted.dlq) == 1
    assert len(attempts_seen) == 3


def test_webhook_ingress_end_to_end_replay_and_poison_handling() -> None:
    conn = _setup_conn()
    now = 1_700_000_000.0
    secret = b"whsec_ingress"
    verifier = WebhookSignatureVerifier(secret, max_age_seconds=60, clock=lambda: now)

    seen: list[str] = []

    def handler(db: sqlite3.Connection, event_id: str, payload: dict[str, object]) -> None:
        if payload.get("fail"):
            raise RuntimeError("downstream error")
        db.execute("INSERT INTO ledger_writes (event_id, amount) VALUES (?, 1)", (event_id,))
        seen.append(event_id)

    consumer = EventConsumer(conn, handler, max_attempts=2, clock=lambda: now)
    ingress = WebhookIngress(verifier, consumer)

    body_ok = b'{"event_id":"evt-ok","kind":"invoice.paid"}'
    sig_ok = sign_payload(secret, 1_700_000_000, body_ok)
    assert ingress.handle_delivery("1700000000", sig_ok, body_ok) == "PROCESSED"
    assert ingress.handle_delivery("1700000000", sig_ok, body_ok) == "DUPLICATE"
    assert seen == ["evt-ok"]

    body_missing_id = b'{"kind":"invoice.paid"}'
    sig_missing = sign_payload(secret, 1_700_000_000, body_missing_id)
    with pytest.raises(WebhookSecurityError):
        ingress.handle_delivery("1700000000", sig_missing, body_missing_id)
