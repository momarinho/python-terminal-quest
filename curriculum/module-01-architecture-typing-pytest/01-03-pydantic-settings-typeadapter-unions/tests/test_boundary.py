from decimal import Decimal

import pytest
from events_schema import (
    CardChargeEvent,
    RefundEvent,
    parse_payload,
    parse_webhook,
    serialize_envelope,
)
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
