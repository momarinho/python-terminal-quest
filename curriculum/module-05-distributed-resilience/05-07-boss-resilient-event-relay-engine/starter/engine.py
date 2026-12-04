from __future__ import annotations

import signal
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from breaker import CircuitBreaker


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
    # TODO: Compute HMAC-SHA256 over f"{timestamp}.".encode() + raw_body
    raise NotImplementedError("TODO: implement sign_webhook_payload")


def compute_backoff_seconds(
    attempt: int,
    base_seconds: float = 0.5,
    cap_seconds: float = 8.0,
    jitter_fn: Callable[[float], float] | None = None,
) -> float:
    """Compute bounded exponential backoff with optional injectable jitter clamped to [0, raw_delay]."""
    # TODO: Validate attempt >= 0, base_seconds >= 0, cap_seconds >= 0 (else ValueError)
    # and apply jitter_fn(raw_delay) clamped to [0.0, raw_delay] when provided
    raise NotImplementedError("TODO: implement compute_backoff_seconds")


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
        # TODO: Signal cooperative shutdown so dispatch_pending stops before starting the next row
        raise NotImplementedError("TODO: implement request_shutdown")

    def install_signal_handlers(self, sig: int = signal.SIGTERM) -> None:
        # TODO: Register signal handler for sig that triggers self.request_shutdown()
        raise NotImplementedError("TODO: implement install_signal_handlers")

    def close(self) -> None:
        # TODO: Idempotently invoke self._on_close() at most once and mark self._closed = True
        raise NotImplementedError("TODO: implement close")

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
        # TODO: Validate non-empty key, compute fingerprint_command, replay or conflict, and insert atomically
        raise NotImplementedError("TODO: implement submit_command")

    def dispatch_pending(self, limit: int = 50) -> DispatchReport:
        """Relay due PENDING rows with HMAC headers, jittered backoff, breaker protection, and bounded drain."""
        # TODO:
        # 1. Fetch due rows (status = 'PENDING' AND next_retry_at <= self._clock()) ordered by rowid ASC up to limit.
        # 2. Before each row, stop cleanly with stopped_early=True if is_shutting_down.
        # 3. Build headers (X-Event-Id, X-Event-Type, plus X-Webhook-Timestamp / X-Webhook-Signature if signing_secret set).
        # 4. Run breaker.call(transport.send) in a daemon worker thread with timed wait + drain_timeout_sec bound;
        #    if drain times out, leave row PENDING unchanged, increment drain_timed_out, set stopped_early=True, and break.
        # 5. Handle CircuitOpenError (no attempt/next_retry_at change), Exception (jittered backoff vs DEAD_LETTER),
        #    and success (PUBLISHED).
        raise NotImplementedError("TODO: implement dispatch_pending")
