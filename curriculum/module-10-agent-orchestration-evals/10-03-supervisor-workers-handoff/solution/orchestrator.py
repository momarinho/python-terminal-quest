from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class UnknownWorkerError(ValueError):
    """Raised when the supervisor routes to an unregistered worker name."""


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
