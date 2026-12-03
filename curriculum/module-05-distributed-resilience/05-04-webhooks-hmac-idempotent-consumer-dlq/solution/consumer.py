from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from webhook import WebhookSecurityError, WebhookSignatureVerifier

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
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    return float(min(cap_seconds, base_seconds * (2**attempt)))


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
        if event_id in self.processed_ids:
            return "DUPLICATE"

        try:
            self._handler(event_id, payload)
        except Exception as exc:
            attempts = self._attempts.get(event_id, 0) + 1
            self._attempts[event_id] = attempts
            if attempts >= self._max_attempts:
                self.dlq.append(
                    DeadLetterRecord(
                        event_id=event_id,
                        payload=dict(payload),
                        attempts=attempts,
                        reason=str(exc),
                    )
                )
                return "DLQ"
            delay = compute_backoff_seconds(
                attempts - 1,
                base_seconds=self._base_backoff,
                cap_seconds=self._cap_backoff,
            )
            self.retry_delays.setdefault(event_id, []).append(delay)
            return "RETRY"

        self.processed_ids.add(event_id)
        return "PROCESSED"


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
        payload = self._verifier.verify_and_parse(timestamp_header, signature_header, raw_body)
        raw_event_id = payload.get("event_id")
        if not isinstance(raw_event_id, str) or not raw_event_id.strip():
            raise WebhookSecurityError("Webhook payload missing non-empty event_id")
        return self._consumer.consume(raw_event_id.strip(), payload)
