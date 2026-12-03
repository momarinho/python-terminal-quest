from __future__ import annotations

import sqlite3
from dataclasses import dataclass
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
        # TODO: Persist serialized CheckpointSnapshot JSON via upsert.
        raise NotImplementedError("TODO: SqliteCheckpointStore.save")

    def load(self, run_id: str) -> CheckpointSnapshot:
        # TODO: Load snapshot JSON or raise CheckpointNotFoundError.
        raise NotImplementedError("TODO: SqliteCheckpointStore.load")

    def close(self) -> None:
        self._conn.close()


class HitlWorkflowEngine:
    """Runs steps, pauses before high-impact actions, and resumes idempotently."""

    def __init__(self, store: SqliteCheckpointStore, executor: ToolExecutor) -> None:
        self.store = store
        self.executor = executor

    def start(
        self,
        run_id: str,
        tenant_id: str,
        steps: list[WorkflowStep],
    ) -> CheckpointSnapshot:
        # TODO: Execute safe steps, pause with WAITING_APPROVAL before high_impact steps.
        raise NotImplementedError("TODO: HitlWorkflowEngine.start")

    def resume(
        self,
        run_id: str,
        steps: list[WorkflowStep],
        *,
        approve: bool,
    ) -> CheckpointSnapshot:
        # TODO: Handle idempotent replay, rejection, and at-most-once high-impact resume.
        raise NotImplementedError("TODO: HitlWorkflowEngine.resume")
