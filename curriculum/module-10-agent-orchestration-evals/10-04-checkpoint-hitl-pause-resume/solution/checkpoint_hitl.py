from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["RUNNING", "WAITING_APPROVAL", "COMPLETED", "REJECTED"]


class CheckpointNotFoundError(KeyError):
    """Raised when no checkpoint exists for a given run_id."""


class InvalidResumeStateError(RuntimeError):
    """Raised when resume() is called on an incompatible checkpoint state."""


@dataclass(frozen=True)
class WorkflowStep:
    step_id: str
    tool_name: str
    payload: dict[str, str]
    high_impact: bool = False


class PendingAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    step_id: str
    tool_name: str
    payload: dict[str, str] = Field(default_factory=dict)


class CheckpointSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    tenant_id: str
    status: RunStatus
    next_step_index: int = 0
    completed_step_ids: list[str] = Field(default_factory=list)
    executed_action_ids: list[str] = Field(default_factory=list)
    results: dict[str, str] = Field(default_factory=dict)
    pending_action: PendingAction | None = None


class ToolExecutor(Protocol):
    def execute(self, tenant_id: str, step: WorkflowStep, action_id: str) -> str: ...


class SqliteCheckpointStore:
    """SQLite persistence layer for durable workflow checkpoints."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS checkpoints (
                run_id TEXT PRIMARY KEY,
                snapshot_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def save(self, snapshot: CheckpointSnapshot) -> None:
        now = datetime.now(UTC).isoformat()
        payload = snapshot.model_dump_json()
        self._conn.execute(
            """
            INSERT INTO checkpoints (run_id, snapshot_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                snapshot_json = excluded.snapshot_json,
                updated_at = excluded.updated_at
            """,
            (snapshot.run_id, payload, now),
        )
        self._conn.commit()

    def load(self, run_id: str) -> CheckpointSnapshot:
        row = self._conn.execute(
            "SELECT snapshot_json FROM checkpoints WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise CheckpointNotFoundError(f"Unknown checkpoint run_id: {run_id}")
        return CheckpointSnapshot.model_validate_json(row[0])

    def close(self) -> None:
        self._conn.close()


class HitlWorkflowEngine:
    """Runs steps, pauses before high-impact actions, and resumes idempotently."""

    def __init__(self, store: SqliteCheckpointStore, executor: ToolExecutor) -> None:
        self.store = store
        self.executor = executor

    def _run_step(self, snapshot: CheckpointSnapshot, step: WorkflowStep, action_id: str) -> None:
        if action_id not in snapshot.executed_action_ids:
            output = self.executor.execute(snapshot.tenant_id, step, action_id)
            snapshot.results[step.step_id] = output
            snapshot.executed_action_ids.append(action_id)
            snapshot.completed_step_ids.append(step.step_id)

    def _advance(
        self,
        snapshot: CheckpointSnapshot,
        steps: list[WorkflowStep],
    ) -> CheckpointSnapshot:
        while snapshot.next_step_index < len(steps):
            step = steps[snapshot.next_step_index]
            action_id = f"{snapshot.run_id}:{step.step_id}"
            if step.high_impact and action_id not in snapshot.executed_action_ids:
                snapshot.status = "WAITING_APPROVAL"
                snapshot.pending_action = PendingAction(
                    action_id=action_id,
                    step_id=step.step_id,
                    tool_name=step.tool_name,
                    payload=dict(step.payload),
                )
                self.store.save(snapshot)
                return snapshot

            self._run_step(snapshot, step, action_id)
            snapshot.next_step_index += 1
            self.store.save(snapshot)

        snapshot.status = "COMPLETED"
        snapshot.pending_action = None
        self.store.save(snapshot)
        return snapshot

    def start(
        self,
        run_id: str,
        tenant_id: str,
        steps: list[WorkflowStep],
    ) -> CheckpointSnapshot:
        snapshot = CheckpointSnapshot(
            run_id=run_id,
            tenant_id=tenant_id,
            status="RUNNING",
        )
        self.store.save(snapshot)
        return self._advance(snapshot, steps)

    def resume(
        self,
        run_id: str,
        steps: list[WorkflowStep],
        *,
        approve: bool,
    ) -> CheckpointSnapshot:
        snapshot = self.store.load(run_id)

        if snapshot.status == "COMPLETED" and approve:
            return snapshot
        if snapshot.status == "REJECTED" and not approve:
            return snapshot
        if snapshot.status != "WAITING_APPROVAL" or snapshot.pending_action is None:
            raise InvalidResumeStateError(
                f"Cannot resume run '{run_id}' from status={snapshot.status}"
            )

        if not approve:
            snapshot.status = "REJECTED"
            snapshot.pending_action = None
            self.store.save(snapshot)
            return snapshot

        pending = snapshot.pending_action
        if not (0 <= snapshot.next_step_index < len(steps)):
            raise InvalidResumeStateError("Checkpoint index out of workflow bounds")
        step = steps[snapshot.next_step_index]
        if step.step_id != pending.step_id:
            raise InvalidResumeStateError(
                f"Step mismatch at index {snapshot.next_step_index}: {step.step_id} != {pending.step_id}"
            )

        self._run_step(snapshot, step, pending.action_id)
        snapshot.next_step_index += 1
        snapshot.pending_action = None
        snapshot.status = "RUNNING"
        self.store.save(snapshot)
        return self._advance(snapshot, steps)
