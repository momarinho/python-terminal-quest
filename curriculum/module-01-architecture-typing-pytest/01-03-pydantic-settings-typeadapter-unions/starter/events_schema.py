from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

_ = (Decimal, Annotated, Literal, BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator)


def parse_payload(raw: dict[str, object]) -> object:
    """Validate standalone PaymentPayload union using pydantic.TypeAdapter."""
    _ = raw
    raise NotImplementedError("Implement parse_payload")


def parse_webhook(raw: dict[str, object]) -> object:
    """Validate strict WebhookEnvelope with extra='forbid'."""
    _ = raw
    raise NotImplementedError("Implement parse_webhook")


def serialize_envelope(envelope: object) -> dict[str, object]:
    """Serialize WebhookEnvelope using JSON-safe mode."""
    _ = envelope
    raise NotImplementedError("Implement serialize_envelope")
