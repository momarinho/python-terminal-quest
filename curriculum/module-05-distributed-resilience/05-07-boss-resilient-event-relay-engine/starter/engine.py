from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from breaker import CircuitBreaker


class Transport(Protocol):
    def send(self, event_id: str, event_type: str, payload: dict[str, object]) -> None: ...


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


class ResilientRelayEngine:
    def __init__(
        self,
        conn: sqlite3.Connection,
        transport: Transport,
        breaker: CircuitBreaker,
        max_attempts: int = 3,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._conn = conn
        self._transport = transport
        self._breaker = breaker
        self._max_attempts = max_attempts
        self._on_close = on_close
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
        """Relay PENDING rows via CircuitBreaker without burning DLQ attempts on CircuitOpenError, honoring shutdown."""
        # TODO: Stop cleanly with stopped_early=True if is_shutting_down before next row;
        # handle CircuitOpenError (no attempt increment), transport Exception (retry vs DEAD_LETTER), and success (PUBLISHED)
        raise NotImplementedError("TODO: implement dispatch_pending")
