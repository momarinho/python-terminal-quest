from __future__ import annotations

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
        # TODO: Validate DELEGATE requires target_worker + task_goal, FINISH requires final_answer.
        raise NotImplementedError("TODO: RoutingDecision._validate_action_fields")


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
        # TODO: Construct minimal WorkerTaskDTO with bounded scoped_facts and spec.allowed_tools.
        raise NotImplementedError("TODO: SupervisorOrchestrator.build_worker_task")

    def run(self, tenant_id: str, goal: str) -> OrchestrationOutcome:
        # TODO: Route tasks, enforce UnknownWorkerError, max_handoffs, and ping-pong escalation.
        raise NotImplementedError("TODO: SupervisorOrchestrator.run")
