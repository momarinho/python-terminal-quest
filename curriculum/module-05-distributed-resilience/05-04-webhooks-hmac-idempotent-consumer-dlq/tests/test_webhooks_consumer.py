from __future__ import annotations

import pytest
from consumer import EventConsumer, WebhookIngress, compute_backoff_seconds
from webhook import WebhookSecurityError, WebhookSignatureVerifier, sign_payload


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


def test_bounded_exponential_backoff() -> None:
    assert compute_backoff_seconds(0, base_seconds=0.5, cap_seconds=4.0) == 0.5
    assert compute_backoff_seconds(1, base_seconds=0.5, cap_seconds=4.0) == 1.0
    assert compute_backoff_seconds(3, base_seconds=0.5, cap_seconds=4.0) == 4.0
    assert compute_backoff_seconds(8, base_seconds=0.5, cap_seconds=4.0) == 4.0
    with pytest.raises(ValueError):
        compute_backoff_seconds(-1)


def test_idempotent_consumer_dedup_retry_backoff_and_dlq() -> None:
    handled: list[str] = []

    def handler(event_id: str, payload: dict[str, object]) -> None:
        if payload.get("poison"):
            raise ValueError("invalid schema")
        handled.append(event_id)

    consumer = EventConsumer(handler, max_attempts=3, base_backoff=0.5, cap_backoff=1.0)

    assert consumer.consume("evt-1", {"ok": True}) == "PROCESSED"
    assert consumer.consume("evt-1", {"ok": True}) == "DUPLICATE"
    assert handled == ["evt-1"]

    assert consumer.consume("evt-bad", {"poison": True}) == "RETRY"
    assert consumer.consume("evt-bad", {"poison": True}) == "RETRY"
    assert consumer.retry_delays["evt-bad"] == [0.5, 1.0]
    assert consumer.consume("evt-bad", {"poison": True}) == "DLQ"

    assert len(consumer.dlq) == 1
    assert consumer.dlq[0].event_id == "evt-bad"
    assert consumer.dlq[0].attempts == 3
    assert "invalid schema" in consumer.dlq[0].reason


def test_webhook_ingress_end_to_end_replay_and_poison_handling() -> None:
    now = 1_700_000_000.0
    secret = b"whsec_ingress"
    verifier = WebhookSignatureVerifier(secret, max_age_seconds=60, clock=lambda: now)

    seen: list[str] = []

    def handler(event_id: str, payload: dict[str, object]) -> None:
        if payload.get("fail"):
            raise RuntimeError("downstream error")
        seen.append(event_id)

    consumer = EventConsumer(handler, max_attempts=2)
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
