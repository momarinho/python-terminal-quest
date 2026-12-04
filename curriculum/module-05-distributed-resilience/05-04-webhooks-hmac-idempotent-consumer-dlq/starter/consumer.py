from __future__ import annotations

import sqlite3
import time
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


def init_consumer_schema(conn: sqlite3.Connection) -> None:
    """Initialize SQLite tables for transactional deduplication, retry backoff, and DLQ."""
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS processed_events (
            event_id TEXT PRIMARY KEY,
            processed_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS event_retries (
            event_id TEXT PRIMARY KEY,
            attempts INTEGER NOT NULL,
            next_retry_at REAL NOT NULL,
            last_delay REAL NOT NULL,
            last_error TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS dead_letter_events (
            event_id TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            attempts INTEGER NOT NULL,
            reason TEXT NOT NULL,
            quarantined_at REAL NOT NULL
        );
        """
    )


def compute_backoff_seconds(
    attempt: int,
    base_seconds: float = 0.5,
    cap_seconds: float = 8.0,
    jitter_fn: Callable[[float], float] | None = None,
) -> float:
    """Compute bounded exponential backoff with optional injectable jitter clamped to [0, raw_delay]."""
    # TODO: Validate attempt >= 0, base_seconds >= 0, cap_seconds >= 0 (else ValueError),
    # compute raw_delay = min(cap_seconds, base_seconds * 2**attempt),
    # and apply jitter_fn(raw_delay) clamped to [0.0, raw_delay] when provided.
    raise NotImplementedError("TODO: implement compute_backoff_seconds")


class EventConsumer:
    def __init__(
        self,
        conn: sqlite3.Connection,
        handler: Callable[[sqlite3.Connection, str, dict[str, object]], None],
        max_attempts: int = 3,
        base_backoff: float = 0.5,
        cap_backoff: float = 8.0,
        jitter_fn: Callable[[float], float] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if base_backoff < 0 or cap_backoff < 0:
            raise ValueError("backoff bounds must be >= 0")
        self._conn = conn
        self._handler = handler
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff
        self._cap_backoff = cap_backoff
        self._jitter_fn = jitter_fn
        self._clock = clock
        self.retry_delays: dict[str, list[float]] = {}

    @property
    def processed_ids(self) -> set[str]:
        """Return all deduplicated event_ids persisted in processed_events."""
        # TODO: Query SELECT event_id FROM processed_events
        raise NotImplementedError("TODO: implement EventConsumer.processed_ids")

    @property
    def dlq(self) -> list[DeadLetterRecord]:
        """Return persisted dead-letter records ordered by rowid ASC."""
        # TODO: Query dead_letter_events ordered by rowid ASC and reconstruct DeadLetterRecord items
        raise NotImplementedError("TODO: implement EventConsumer.dlq")

    def next_retry_at(self, event_id: str) -> float | None:
        """Return scheduled next_retry_at timestamp for event_id if pending retry, else None."""
        # TODO: Query event_retries for next_retry_at
        raise NotImplementedError("TODO: implement EventConsumer.next_retry_at")

    def consume(self, event_id: str, payload: dict[str, object]) -> ConsumeOutcome:
        """Process event transactionally with persisted dedup, next_retry_at gating, jittered backoff, and DLQ."""
        # TODO:
        # 1. Return "DUPLICATE" if event_id exists in processed_events.
        # 2. Return "DLQ" without re-running handler or duplicating rows if event_id exists in dead_letter_events.
        # 3. If event_id exists in event_retries and self._clock() < next_retry_at, return "RETRY" without invoking handler.
        # 4. Inside one `with self._conn:` transaction, insert into processed_events, delete any event_retries row,
        #    and invoke self._handler(self._conn, event_id, payload) -> return "PROCESSED".
        # 5. On Exception: after rollback, increment attempts; if >= max_attempts quarantine into dead_letter_events ("DLQ"),
        #    else compute jittered backoff, record in retry_delays, upsert event_retries with next_retry_at ("RETRY").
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
        # and delegate to self._consumer.consume(event_id.strip(), payload)
        raise NotImplementedError("TODO: implement WebhookIngress.handle_delivery")
