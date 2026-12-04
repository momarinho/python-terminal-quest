from __future__ import annotations

import json
import sqlite3
import time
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
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    if base_seconds < 0 or cap_seconds < 0:
        raise ValueError("backoff bounds must be >= 0")
    raw_delay = float(min(cap_seconds, base_seconds * (2**attempt)))
    if jitter_fn is None:
        return raw_delay
    jittered = float(jitter_fn(raw_delay))
    return max(0.0, min(raw_delay, jittered))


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
        rows = self._conn.execute("SELECT event_id FROM processed_events").fetchall()
        return {str(row["event_id"]) for row in rows}

    @property
    def dlq(self) -> list[DeadLetterRecord]:
        rows = self._conn.execute(
            """
            SELECT event_id, payload_json, attempts, reason
            FROM dead_letter_events
            ORDER BY rowid ASC
            """
        ).fetchall()
        return [
            DeadLetterRecord(
                event_id=str(row["event_id"]),
                payload=json.loads(str(row["payload_json"])),
                attempts=int(row["attempts"]),
                reason=str(row["reason"]),
            )
            for row in rows
        ]

    def next_retry_at(self, event_id: str) -> float | None:
        row = self._conn.execute(
            "SELECT next_retry_at FROM event_retries WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        return float(row["next_retry_at"]) if row is not None else None

    def consume(self, event_id: str, payload: dict[str, object]) -> ConsumeOutcome:
        """Process event transactionally with persisted dedup, next_retry_at gating, jittered backoff, and DLQ."""
        already_processed = self._conn.execute(
            "SELECT 1 FROM processed_events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        if already_processed is not None:
            return "DUPLICATE"

        already_dlq = self._conn.execute(
            "SELECT 1 FROM dead_letter_events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        if already_dlq is not None:
            return "DLQ"

        retry_row = self._conn.execute(
            "SELECT attempts, next_retry_at FROM event_retries WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        prev_attempts = 0
        if retry_row is not None:
            prev_attempts = int(retry_row["attempts"])
            if self._clock() < float(retry_row["next_retry_at"]):
                return "RETRY"

        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO processed_events (event_id, processed_at) VALUES (?, ?)",
                    (event_id, self._clock()),
                )
                self._conn.execute(
                    "DELETE FROM event_retries WHERE event_id = ?",
                    (event_id,),
                )
                self._handler(self._conn, event_id, payload)
        except Exception as exc:
            attempts = prev_attempts + 1
            if attempts >= self._max_attempts:
                payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
                with self._conn:
                    self._conn.execute(
                        "DELETE FROM event_retries WHERE event_id = ?",
                        (event_id,),
                    )
                    self._conn.execute(
                        """
                        INSERT INTO dead_letter_events (
                            event_id, payload_json, attempts, reason, quarantined_at
                        )
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (event_id, payload_json, attempts, str(exc), self._clock()),
                    )
                return "DLQ"

            delay = compute_backoff_seconds(
                attempts - 1,
                base_seconds=self._base_backoff,
                cap_seconds=self._cap_backoff,
                jitter_fn=self._jitter_fn,
            )
            due_at = self._clock() + delay
            self.retry_delays.setdefault(event_id, []).append(delay)
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO event_retries (
                        event_id, attempts, next_retry_at, last_delay, last_error
                    )
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(event_id) DO UPDATE SET
                        attempts = excluded.attempts,
                        next_retry_at = excluded.next_retry_at,
                        last_delay = excluded.last_delay,
                        last_error = excluded.last_error
                    """,
                    (event_id, attempts, due_at, delay, str(exc)),
                )
            return "RETRY"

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
