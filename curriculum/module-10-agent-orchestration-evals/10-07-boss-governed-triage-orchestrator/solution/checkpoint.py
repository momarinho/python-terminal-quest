from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TriageStatus = Literal[
    "RUNNING",
    "WAITING_APPROVAL",
    "COMPLETED",
    "REJECTED",
    "HALTED_BUDGET",
    "ESCALATED_PING_PONG",
]


class CheckpointNotFoundError(KeyError):
    """Raised when a run_id has no saved checkpoint."""


class PendingMcpAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    step: int
    worker_name: str
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)


class TriageSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    tenant_id: str
    role: str
    goal: str
    status: TriageStatus
    steps_used: int = 0
    tokens_used: int = 0
    usd_spent: Decimal = Decimal("0")
    handoff_summaries: list[str] = Field(default_factory=list)
    executed_action_ids: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    final_answer: str = ""
    pending_action: PendingMcpAction | None = None


class SqliteTriageStore:
    """Persistent SQLite store for governed triage checkpoints."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS triage_checkpoints (
                run_id TEXT PRIMARY KEY,
                snapshot_json TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def save(self, snapshot: TriageSnapshot) -> None:
        self._conn.execute(
            """
            INSERT INTO triage_checkpoints (run_id, snapshot_json)
            VALUES (?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                snapshot_json = excluded.snapshot_json
            """,
            (snapshot.run_id, snapshot.model_dump_json()),
        )
        self._conn.commit()

    def load(self, run_id: str) -> TriageSnapshot:
        row = self._conn.execute(
            "SELECT snapshot_json FROM triage_checkpoints WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise CheckpointNotFoundError(f"Checkpoint not found for run_id={run_id!r}")
        return TriageSnapshot.model_validate_json(row[0])

    def close(self) -> None:
        self._conn.close()
