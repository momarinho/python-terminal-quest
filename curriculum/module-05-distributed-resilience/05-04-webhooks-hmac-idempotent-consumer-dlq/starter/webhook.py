from __future__ import annotations

import time
from collections.abc import Callable


class WebhookSecurityError(PermissionError):
    """Raised when a webhook timestamp, signature, or payload fails validation."""


def sign_payload(secret: bytes, timestamp: int, raw_body: bytes) -> str:
    """Return 'sha256=<hex>' HMAC-SHA256 signature over '{timestamp}.{raw_body}'."""
    # TODO: Compute HMAC-SHA256 over f"{timestamp}.".encode() + raw_body
    raise NotImplementedError("TODO: implement sign_payload")


class WebhookSignatureVerifier:
    def __init__(
        self,
        secret: bytes,
        max_age_seconds: int = 300,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._secret = secret
        self._max_age_seconds = max_age_seconds
        self._clock = clock

    def verify_and_parse(
        self,
        timestamp_header: str,
        signature_header: str,
        raw_body: bytes,
    ) -> dict[str, object]:
        """Verify replay window + constant-time HMAC-SHA256 and parse JSON object."""
        # TODO:
        # 1. Parse timestamp_header as int (else WebhookSecurityError)
        # 2. Enforce abs(self._clock() - ts) <= self._max_age_seconds (else WebhookSecurityError)
        # 3. Compare sign_payload(...) vs signature_header.strip() via hmac.compare_digest
        # 4. Decode UTF-8 JSON dict (else WebhookSecurityError)
        raise NotImplementedError("TODO: implement WebhookSignatureVerifier.verify_and_parse")
