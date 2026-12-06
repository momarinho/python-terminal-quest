from decimal import Decimal

import pytest
from doubles import FakeUserRepo, SpyEmailSender, StubTokenGenerator
from events_schema import (
    CardChargeEvent,
    RefundEvent,
    parse_payload,
    parse_webhook,
    serialize_envelope,
)
from notifier_service import PasswordResetService
from pydantic import ValidationError
from settings import AppSettings


def test_app_settings_env_and_secret_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SVC_SERVICE_NAME", "  ledger-core ")
    monkeypatch.setenv("SVC_API_TOKEN", "sk_live_secret_token")
    cfg = AppSettings()
    assert cfg.service_name == "ledger-core"
    assert "sk_live_secret_token" not in repr(cfg)
    assert cfg.api_token.get_secret_value() == "sk_live_secret_token"

    monkeypatch.setenv("SVC_API_TOKEN", "   ")
    with pytest.raises(ValidationError):
        AppSettings()


def test_type_adapter_discriminated_union_and_strict_envelope() -> None:
    card = parse_payload({"kind": "card", "amount": "42.50", "last4": "4242"})
    assert isinstance(card, CardChargeEvent)
    assert card.amount == Decimal("42.50")

    refund = parse_payload(
        {"kind": "refund", "amount": "10.00", "partial": True, "reason": "duplicate"}
    )
    assert isinstance(refund, RefundEvent)

    with pytest.raises(ValidationError):
        parse_payload({"kind": "refund", "amount": "10.00", "partial": True})

    env = parse_webhook(
        {
            "event_id": "  evt_99 ",
            "payload": {"kind": "pix", "amount": "15.00", "pix_key": "ops@acme.io"},
        }
    )
    assert serialize_envelope(env) == {
        "event_id": "evt_99",
        "payload": {"kind": "pix", "amount": "15.00", "pix_key": "ops@acme.io"},
    }

    with pytest.raises(ValidationError):
        parse_webhook(
            {
                "event_id": "evt_extra",
                "unexpected": True,
                "payload": {"kind": "card", "amount": "1.00", "last4": "1234"},
            }
        )


def test_doubles_and_password_reset_service_behavior() -> None:
    repo = FakeUserRepo(["  Ana@ACME.dev "])
    assert repo.exists("ANA@acme.dev") is True
    assert repo.exists("ghost@acme.dev") is False

    token_calls = 0

    class CountingStub(StubTokenGenerator):
        def next_token(self) -> str:
            nonlocal token_calls
            token_calls += 1
            return super().next_token()

    tokens = CountingStub("tok-42")
    spy = SpyEmailSender()
    svc = PasswordResetService(repo, tokens, spy)

    assert svc.request_reset("ghost@acme.dev") is False
    assert svc.request_reset("   ") is False
    assert token_calls == 0
    assert spy.sent == []

    assert svc.request_reset("  ANA@acme.dev ") is True
    assert token_calls == 1
    assert spy.sent == [("ana@acme.dev", "tok-42")]

    spy.close()
    assert spy.closed is True
    assert spy.sent == []
    with pytest.raises(RuntimeError):
        spy.send("ana@acme.dev", "tok-42")
