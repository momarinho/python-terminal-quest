from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

_ = (Decimal, Annotated, Literal, ConfigDict, Field, TypeAdapter, field_validator, model_validator)


class CardChargeEvent(BaseModel):
    kind: Literal["card"] = "card"
    amount: Decimal = Decimal("0")
    last4: str = ""


class PixTransferEvent(BaseModel):
    kind: Literal["pix"] = "pix"
    amount: Decimal = Decimal("0")
    pix_key: str = ""


class RefundEvent(BaseModel):
    kind: Literal["refund"] = "refund"
    amount: Decimal = Decimal("0")
    partial: bool = False
    reason: str | None = None


class WebhookEnvelope(BaseModel):
    event_id: str = ""
    payload: object = None


def parse_payload(raw: dict[str, object]) -> object:
    """Validate standalone PaymentPayload union using pydantic.TypeAdapter."""
    _ = raw
    raise NotImplementedError("Implement parse_payload")


def parse_webhook(raw: dict[str, object]) -> WebhookEnvelope:
    """Validate strict WebhookEnvelope with extra='forbid'."""
    _ = raw
    raise NotImplementedError("Implement parse_webhook")


def serialize_envelope(envelope: WebhookEnvelope) -> dict[str, object]:
    """Serialize WebhookEnvelope using JSON-safe mode."""
    _ = envelope
    raise NotImplementedError("Implement serialize_envelope")
