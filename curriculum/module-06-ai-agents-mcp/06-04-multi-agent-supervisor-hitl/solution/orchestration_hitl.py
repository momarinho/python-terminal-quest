from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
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
        bounded_facts = tuple(
            fact.strip()[:200]
            for fact in decision.scoped_facts[: self.max_scoped_facts]
            if fact.strip()
        )
        return WorkerTaskDTO(
            task_id=task_id,
            tenant_id=tenant_id,
            goal=decision.task_goal.strip(),
            scoped_facts=bounded_facts,
            allowed_tools=spec.allowed_tools,
        )

    def run(self, tenant_id: str, goal: str) -> OrchestrationOutcome:
        handoffs: list[HandoffRecord] = []
        summaries: list[str] = []
        total_tokens = 0
        edge_counts: Counter[tuple[str, str]] = Counter()
        prev_worker: str | None = None
        last_signature: tuple[str, str] | None = None
        consecutive_repeats = 0

        for step in range(1, self.max_handoffs + 2):
            decision = self.supervisor.route(goal, tuple(summaries), step)
            if decision.action == "FINISH":
                return OrchestrationOutcome(
                    status="COMPLETED",
                    final_answer=decision.final_answer.strip(),
                    handoffs=tuple(handoffs),
                    total_tokens=total_tokens,
                )

            if len(handoffs) >= self.max_handoffs:
                return OrchestrationOutcome(
                    status="MAX_HANDOFFS_EXCEEDED",
                    final_answer="Escalated: handoff ceiling reached.",
                    handoffs=tuple(handoffs),
                    total_tokens=total_tokens,
                )

            target = (decision.target_worker or "").strip()
            spec = self.workers.get(target)
            if spec is None:
                raise UnknownWorkerError(f"Unknown worker: {target!r}")

            signature = (target, decision.task_goal.strip().lower())
            if signature == last_signature:
                consecutive_repeats += 1
            else:
                consecutive_repeats = 1
                last_signature = signature
            if consecutive_repeats >= self.max_ping_pong:
                return OrchestrationOutcome(
                    status="ESCALATED_PING_PONG",
                    final_answer=f"Escalated: repeated task signature on worker '{target}'.",
                    handoffs=tuple(handoffs),
                    total_tokens=total_tokens,
                )

            if prev_worker is not None and prev_worker != target:
                edge = (prev_worker, target)
                reverse_edge = (target, prev_worker)
                edge_counts[edge] += 1
                if edge_counts[reverse_edge] >= 1 and edge_counts[edge] >= self.max_ping_pong:
                    return OrchestrationOutcome(
                        status="ESCALATED_PING_PONG",
                        final_answer=f"Escalated: ping-pong loop between '{prev_worker}' and '{target}'.",
                        handoffs=tuple(handoffs),
                        total_tokens=total_tokens,
                    )

            task = self.build_worker_task(
                task_id=f"{tenant_id}-step-{step}",
                tenant_id=tenant_id,
                spec=spec,
                decision=decision,
            )
            result = spec.handler.execute(task)
            total_tokens += result.tokens_used
            handoffs.append(
                HandoffRecord(
                    step=step,
                    worker_name=target,
                    task=task,
                    result=result,
                )
            )
            summaries.append(f"{target}: {result.summary}")
            prev_worker = target

        return OrchestrationOutcome(
            status="MAX_HANDOFFS_EXCEEDED",
            final_answer="Escalated: handoff ceiling reached.",
            handoffs=tuple(handoffs),
            total_tokens=total_tokens,
        )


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
