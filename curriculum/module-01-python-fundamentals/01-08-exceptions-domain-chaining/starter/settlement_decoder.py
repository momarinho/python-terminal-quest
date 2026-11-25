import json


class SettlementError(Exception):
    """Base error for settlement decoding."""


class PayloadDecodeError(SettlementError):
    """Raised when raw JSON is malformed or not a JSON object."""


class InvalidAmountError(SettlementError):
    """Raised when amount_cents is missing or non-positive."""


def decode_settlement(raw_json: str, audit_log: list[str]) -> dict[str, object]:
    """Decode settlement JSON: validate tx_id (stripped non-blank str) & amount_cents (positive non-bool int), append 'OK' on success, always append 'RELEASED'."""
    # TODO: use try/except (raise PayloadDecodeError from exc)/else/finally
    return json.loads(raw_json)
