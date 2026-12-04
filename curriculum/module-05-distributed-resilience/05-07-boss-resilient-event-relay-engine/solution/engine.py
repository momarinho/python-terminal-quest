from __future__ import annotations

import hashlib
import hmac
import json
import signal
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from breaker import CircuitBreaker, CircuitOpenError
from idempotency import (
    EmptyIdempotencyKeyError,
    IdempotencyConflictError,
    fingerprint_command,
)


class Transport(Protocol):
    def send(
        self,
        event_id: str,
        event_type: str,
        payload: dict[str, object],
        headers: dict[str, str],
    ) -> None: ...


@dataclass(frozen=True)
class SubmitResult:
    event_id: str
    replayed: bool


@dataclass(frozen=True)
class DispatchReport:
    published: int
    retried: int
    dead_lettered: int
    skipped_circuit_open: int
    stopped_early: bool = False
    drain_timed_out: int = 0


def sign_webhook_payload(secret: bytes, timestamp: int, raw_body: bytes) -> str:
    """Return 'sha256=<hex>' HMAC-SHA256 signature over '{timestamp}.{raw_body}'."""
    msg = f"{timestamp}.".encode() + raw_body
    digest = hmac.new(secret, msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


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


class ResilientRelayEngine:
    def __init__(
        self,
        conn: sqlite3.Connection,
        transport: Transport,
        breaker: CircuitBreaker,
        max_attempts: int = 3,
        on_close: Callable[[], None] | None = None,
        *,
        base_backoff: float = 0.5,
        cap_backoff: float = 8.0,
        jitter_fn: Callable[[float], float] | None = None,
        signing_secret: bytes | None = None,
        drain_timeout_sec: float = 0.25,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if drain_timeout_sec < 0:
            raise ValueError("drain_timeout_sec must be >= 0")
        if base_backoff < 0 or cap_backoff < 0:
            raise ValueError("backoff bounds must be >= 0")
        self._conn = conn
        self._transport = transport
        self._breaker = breaker
        self._max_attempts = max_attempts
        self._on_close = on_close
        self._base_backoff = base_backoff
        self._cap_backoff = cap_backoff
        self._jitter_fn = jitter_fn
        self._signing_secret = signing_secret
        self._drain_timeout_sec = drain_timeout_sec
        self._clock = clock
        self._shutdown_event = threading.Event()
        self._closed = False

    @property
    def is_shutting_down(self) -> bool:
        return self._shutdown_event.is_set()

    @property
    def is_closed(self) -> bool:
        return self._closed

    def request_shutdown(self) -> None:
        self._shutdown_event.set()

    def _on_signal(self, _signum: int, _frame: object) -> None:
        self.request_shutdown()

    def install_signal_handlers(self, sig: int = signal.SIGTERM) -> None:
        signal.signal(sig, self._on_signal)

    def close(self) -> None:
        if not self._closed:
            if self._on_close is not None:
                self._on_close()
            self._closed = True

    def __enter__(self) -> ResilientRelayEngine:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def submit_command(
        self,
        idempotency_key: str,
        event_type: str,
        payload: dict[str, object],
    ) -> SubmitResult:
        """Deduplicate via idempotency_keys and enqueue PENDING outbox row using event_id = f'evt-{key}'."""
        key = idempotency_key.strip()
        if not key:
            raise EmptyIdempotencyKeyError("idempotency_key must not be empty")
        payload_hash = fingerprint_command(event_type, payload)

        with self._conn:
            existing = self._conn.execute(
                "SELECT payload_hash, event_id FROM idempotency_keys WHERE key = ?",
                (key,),
            ).fetchone()
            if existing is not None:
                if str(existing["payload_hash"]) != payload_hash:
                    raise IdempotencyConflictError(
                        f"Idempotency key '{key}' already used for another payload"
                    )
                return SubmitResult(event_id=str(existing["event_id"]), replayed=True)

            event_id = f"evt-{key}"
            payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            self._conn.execute(
                "INSERT INTO idempotency_keys (key, payload_hash, event_id) VALUES (?, ?, ?)",
                (key, payload_hash, event_id),
            )
            self._conn.execute(
                """
                INSERT INTO outbox_events (id, event_type, payload_json, status, next_retry_at)
                VALUES (?, ?, ?, 'PENDING', 0.0)
                """,
                (event_id, event_type, payload_json),
            )
        return SubmitResult(event_id=event_id, replayed=False)

    def _build_headers(
        self,
        event_id: str,
        event_type: str,
        canonical_body: bytes,
    ) -> dict[str, str]:
        headers = {
            "X-Event-Id": event_id,
            "X-Event-Type": event_type,
        }
        if self._signing_secret is not None:
            ts = int(self._clock())
            headers["X-Webhook-Timestamp"] = str(ts)
            headers["X-Webhook-Signature"] = sign_webhook_payload(
                self._signing_secret, ts, canonical_body
            )
        return headers

    def _send_with_drain(
        self,
        event_id: str,
        event_type: str,
        payload: dict[str, object],
        headers: dict[str, str],
    ) -> tuple[bool, Exception | None]:
        done_event = threading.Event()
        errors: list[Exception] = []

        def _exec() -> None:
            try:
                self._breaker.call(
                    lambda: self._transport.send(event_id, event_type, payload, headers)
                )
            except Exception as exc:
                errors.append(exc)
            finally:
                done_event.set()

        worker = threading.Thread(target=_exec, daemon=True)
        worker.start()

        while not done_event.is_set() and not self._shutdown_event.is_set():
            done_event.wait(timeout=0.005)

        if not done_event.is_set():
            deadline = time.monotonic() + self._drain_timeout_sec
            while not done_event.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                done_event.wait(timeout=remaining)

        if not done_event.is_set():
            return False, None
        return True, (errors[0] if errors else None)

    def dispatch_pending(self, limit: int = 50) -> DispatchReport:
        """Relay due PENDING rows with HMAC headers, jittered backoff, breaker protection, and bounded drain."""
        now = self._clock()
        rows = self._conn.execute(
            """
            SELECT id, event_type, payload_json, attempts
            FROM outbox_events
            WHERE status = 'PENDING' AND next_retry_at <= ?
            ORDER BY rowid ASC
            LIMIT ?
            """,
            (now, limit),
        ).fetchall()

        published = 0
        retried = 0
        dead_lettered = 0
        skipped_open = 0
        stopped_early = False
        drain_timed_out = 0

        for row in rows:
            if self._shutdown_event.is_set():
                stopped_early = True
                break

            event_id = str(row["id"])
            event_type = str(row["event_type"])
            raw_json = str(row["payload_json"])
            payload = json.loads(raw_json)
            prev_attempts = int(row["attempts"])
            headers = self._build_headers(event_id, event_type, raw_json.encode("utf-8"))

            completed, err = self._send_with_drain(event_id, event_type, payload, headers)
            if not completed:
                drain_timed_out += 1
                stopped_early = True
                break

            if isinstance(err, CircuitOpenError):
                skipped_open += 1
            elif err is not None:
                next_attempts = prev_attempts + 1
                if next_attempts >= self._max_attempts:
                    dead_lettered += 1
                    with self._conn:
                        self._conn.execute(
                            """
                            UPDATE outbox_events
                            SET status = 'DEAD_LETTER', attempts = ?, last_error = ?
                            WHERE id = ?
                            """,
                            (next_attempts, str(err), event_id),
                        )
                else:
                    retried += 1
                    delay = compute_backoff_seconds(
                        next_attempts - 1,
                        base_seconds=self._base_backoff,
                        cap_seconds=self._cap_backoff,
                        jitter_fn=self._jitter_fn,
                    )
                    next_due = self._clock() + delay
                    with self._conn:
                        self._conn.execute(
                            """
                            UPDATE outbox_events
                            SET status = 'PENDING', attempts = ?, next_retry_at = ?, last_error = ?
                            WHERE id = ?
                            """,
                            (next_attempts, next_due, str(err), event_id),
                        )
            else:
                published += 1
                with self._conn:
                    self._conn.execute(
                        """
                        UPDATE outbox_events
                        SET status = 'PUBLISHED', attempts = ?, last_error = ''
                        WHERE id = ?
                        """,
                        (prev_attempts + 1, event_id),
                    )

        return DispatchReport(
            published=published,
            retried=retried,
            dead_lettered=dead_lettered,
            skipped_circuit_open=skipped_open,
            stopped_early=stopped_early,
            drain_timed_out=drain_timed_out,
        )
