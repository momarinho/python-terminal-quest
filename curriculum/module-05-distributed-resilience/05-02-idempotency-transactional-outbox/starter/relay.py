from __future__ import annotations

import sqlite3
from typing import Protocol


class BrokerClient(Protocol):
    def publish(self, event_type: str, payload: dict[str, object]) -> None: ...


class OutboxRelay:
    def __init__(self, conn: sqlite3.Connection, broker: BrokerClient) -> None:
        self._conn = conn
        self._broker = broker

    def flush_pending(self, limit: int = 50) -> tuple[int, int]:
        """Publish PENDING events and return (published_count, failed_count)."""
        # TODO: Poll PENDING outbox rows ordered by rowid ASC, publish via self._broker.publish,
        # mark PUBLISHED (attempts + 1, last_error='') on success or keep PENDING (attempts + 1, last_error=str(exc)) on error.
        raise NotImplementedError("TODO: implement OutboxRelay.flush_pending")
