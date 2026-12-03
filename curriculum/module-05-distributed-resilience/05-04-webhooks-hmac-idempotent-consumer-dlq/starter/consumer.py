from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from webhook import WebhookSignatureVerifier

ConsumeOutcome = Literal["PROCESSED", "DUPLICATE", "RETRY", "DLQ"]


@dataclass(frozen=True)
class DeadLetterRecord:
    event_id: str
    payload: dict[str, object]
    attempts: int
    reason: str


def compute_backoff_seconds(
    attempt: int,
    base_seconds: float = 0.5,
    cap_seconds: float = 8.0,
) -> float:
    """Compute bounded exponential backoff min(cap_seconds, base_seconds * 2**attempt)."""
    # TODO: Validate attempt >= 0 (else ValueError) and return capped exponential delay
    raise NotImplementedError("TODO: implement compute_backoff_seconds")


class EventConsumer:
    def __init__(
        self,
        handler: Callable[[str, dict[str, object]], None],
        max_attempts: int = 3,
        base_backoff: float = 0.5,
        cap_backoff: float = 8.0,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._handler = handler
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff
        self._cap_backoff = cap_backoff
        self.processed_ids: set[str] = set()
        self._attempts: dict[str, int] = {}
        self.retry_delays: dict[str, list[float]] = {}
        self.dlq: list[DeadLetterRecord] = []

    def consume(self, event_id: str, payload: dict[str, object]) -> ConsumeOutcome:
        """Process event idempotently, track bounded backoff on retry, or quarantine to DLQ."""
        # TODO:
        # 1. Return "DUPLICATE" if event_id is already in self.processed_ids
        # 2. Call self._handler(event_id, payload); on success add to processed_ids and return "PROCESSED"
        # 3. On Exception: increment _attempts; if >= _max_attempts append DeadLetterRecord and return "DLQ",
        #    else append compute_backoff_seconds(attempts - 1, base_backoff, cap_backoff) to retry_delays and return "RETRY"
        raise NotImplementedError("TODO: implement EventConsumer.consume")


class WebhookIngress:
    def __init__(
        self,
        verifier: WebhookSignatureVerifier,
        consumer: EventConsumer,
    ) -> None:
        self._verifier = verifier
        self._consumer = consumer

    def handle_delivery(
        self,
        timestamp_header: str,
        signature_header: str,
        raw_body: bytes,
    ) -> ConsumeOutcome:
        """Authenticate webhook delivery and route it to the idempotent consumer."""
        # TODO: Verify/parse via self._verifier, require non-empty str event_id (else WebhookSecurityError),
        # and delegate to self._consumer.consume(event_id, payload)
        raise NotImplementedError("TODO: implement WebhookIngress.handle_delivery")
