from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class UnknownWorkerError(ValueError):
    """Raised when the supervisor routes to an unregistered worker name."""


class CheckpointNotFoundError(KeyError):
    """Raised when no checkpoint exists for a given run_id."""


class InvalidResumeStateError(RuntimeError):
    """Raised when resume() is called on an incompatible checkpoint state."""


class WorkerTaskDTO(BaseModel):
    """Minimal isolated task payload handed from supervisor to a worker."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task_id: str
    tenant_id: str
    goal: str = Field(min_length=3)
    scoped_facts: tuple[str, ...] = ()
    allowed_tools: tuple[str, ...] = ()


class WorkerResultDTO(BaseModel):
    """Compact summary returned by a worker to the supervisor."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    worker_name: str
    summary: str
    artifacts: dict[str, str] = Field(default_factory=dict)
    tokens_used: int = Field(ge=0, default=0)


class RoutingDecision(BaseModel):
    """Typed routing decision emitted by the supervisor."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["DELEGATE", "FINISH"]
    target_worker: str | None = None
    task_goal: str = ""
    scoped_facts: list[str] = Field(default_factory=list)
    final_answer: str = ""

    @model_validator(mode="after")
    def _validate_action_fields(self) -> RoutingDecision:
        if self.action == "DELEGATE":
            if not self.target_worker or not self.target_worker.strip():
                raise ValueError("DELEGATE requires a non-empty target_worker")
            if not self.task_goal.strip():
                raise ValueError("DELEGATE requires a non-empty task_goal")
        elif not self.final_answer.strip():
            raise ValueError("FINISH requires a non-empty final_answer")
        return self


class WorkerPort(Protocol):
    def execute(self, task: WorkerTaskDTO) -> WorkerResultDTO: ...


class SupervisorPort(Protocol):
    def route(
        self,
        goal: str,
        handoff_summaries: tuple[str, ...],
        step: int,
    ) -> RoutingDecision: ...


@dataclass(frozen=True)
class WorkerSpec:
    name: str
    allowed_tools: tuple[str, ...]
    handler: WorkerPort


@dataclass(frozen=True)
class HandoffRecord:
    step: int
    worker_name: str
    task: WorkerTaskDTO
    result: WorkerResultDTO


OrchestrationStatus = Literal["COMPLETED", "ESCALATED_PING_PONG", "MAX_HANDOFFS_EXCEEDED"]


@dataclass(frozen=True)
class OrchestrationOutcome:
    status: OrchestrationStatus
    final_answer: str
    handoffs: tuple[HandoffRecord, ...]
    total_tokens: int


class SupervisorOrchestrator:
    """Coordinates Supervisor -> Workers with DTO isolation and ping-pong protection."""

    def __init__(
        self,
        supervisor: SupervisorPort,
        workers: dict[str, WorkerSpec],
        *,
        max_handoffs: int = 6,
        max_ping_pong: int = 2,
        max_scoped_facts: int = 4,
    ) -> None:
        if max_handoffs < 1 or max_ping_pong < 1 or max_scoped_facts < 1:
            raise ValueError("Bounds must be >= 1")
        self.supervisor = supervisor
        self.workers = dict(workers)
        self.max_handoffs = max_handoffs
        self.max_ping_pong = max_ping_pong
        self.max_scoped_facts = max_scoped_facts

    def build_worker_task(
        self,
        *,
        task_id: str,
        tenant_id: str,
        spec: WorkerSpec,
        decision: RoutingDecision,
    ) -> WorkerTaskDTO:
        """Build a bounded WorkerTaskDTO with at most max_scoped_facts (each <= 200 chars)."""
        raise NotImplementedError("Implement SupervisorOrchestrator.build_worker_task")

    def run(self, tenant_id: str, goal: str) -> OrchestrationOutcome:
        """Run Supervisor -> Workers loop with ping-pong detection and max_handoffs ceiling."""
        raise NotImplementedError("Implement SupervisorOrchestrator.run")


RunStatus = Literal["RUNNING", "WAITING_APPROVAL", "COMPLETED", "REJECTED"]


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
        """Persist or upsert CheckpointSnapshot by run_id."""
        raise NotImplementedError("Implement SqliteCheckpointStore.save")

    def load(self, run_id: str) -> CheckpointSnapshot:
        """Load CheckpointSnapshot by run_id or raise CheckpointNotFoundError."""
        raise NotImplementedError("Implement SqliteCheckpointStore.load")

    def close(self) -> None:
        self._conn.close()


class HitlWorkflowEngine:
    """Runs steps, pauses before high-impact actions, and resumes idempotently."""

    def __init__(self, store: SqliteCheckpointStore, executor: ToolExecutor) -> None:
        self.store = store
        self.executor = executor

    def start(self, run_id: str, tenant_id: str, steps: list[WorkflowStep]) -> CheckpointSnapshot:
        """Start workflow and advance until COMPLETED or WAITING_APPROVAL."""
        raise NotImplementedError("Implement HitlWorkflowEngine.start")

    def resume(
        self,
        run_id: str,
        steps: list[WorkflowStep],
        *,
        approve: bool,
    ) -> CheckpointSnapshot:
        """Resume a WAITING_APPROVAL checkpoint idempotently upon human approval or rejection."""
        raise NotImplementedError("Implement HitlWorkflowEngine.resume")
