from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

from checkpoint import SqliteTriageStore, TriageSnapshot
from knowledge import TenantKnowledgeBase
from mcp_tools import HardenedMcpRegistry
from pydantic import BaseModel, ConfigDict, Field


class TriageBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(ge=1)
    max_tokens: int = Field(ge=1)
    max_usd: Decimal = Field(gt=Decimal("0"))


class WorkerHandoffDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task_id: str
    tenant_id: str
    role: str
    goal: str
    scoped_facts: tuple[str, ...] = ()
    allowed_tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlannerDecision:
    action: Literal["DELEGATE", "FINISH"]
    worker_name: str | None = None
    task_goal: str = ""
    scoped_facts: tuple[str, ...] = ()
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None
    final_answer: str = ""
    cited_doc_ids: tuple[str, ...] = ()
    tokens_used: int = 0
    cost_usd: Decimal = Decimal("0")


class SupervisorPlannerPort(Protocol):
    def next_decision(
        self,
        goal: str,
        handoff_summaries: tuple[str, ...],
        step: int,
    ) -> PlannerDecision: ...


class WorkerExecutorPort(Protocol):
    def run(
        self,
        handoff: WorkerHandoffDTO,
        kb: TenantKnowledgeBase,
        mcp: HardenedMcpRegistry,
    ) -> str: ...


@dataclass(frozen=True)
class TriageEvalCase:
    case_id: str
    expected_doc_ids: list[str]
    expected_tool: str | None


@dataclass(frozen=True)
class TriageEvalObservation:
    case_id: str
    retrieved_doc_ids: list[str]
    chosen_tool: str | None
    grounded: bool
    latency_ms: float
    cost_usd: Decimal


class TriageEvalPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_recall_at_k: float = Field(ge=0.0, le=1.0)
    min_mrr_at_k: float = Field(ge=0.0, le=1.0)
    min_groundedness: float = Field(ge=0.0, le=1.0)
    min_tool_accuracy: float = Field(ge=0.0, le=1.0)
    max_p95_latency_ms: float = Field(gt=0.0)
    max_total_cost_usd: Decimal = Field(gt=Decimal("0"))


@dataclass(frozen=True)
class EvalSummary:
    total_cases: int
    mean_recall_at_k: float
    mean_mrr_at_k: float
    mean_groundedness: float
    tool_accuracy: float
    p95_latency_ms: float
    total_cost_usd: Decimal


@dataclass(frozen=True)
class EvalReport:
    passed: bool
    failed_gates: tuple[str, ...]
    summary: EvalSummary


class GovernedTriageOrchestrator:
    """Governed multi-agent orchestrator integrating RAG, hardened MCP, HITL, and budgets."""

    def __init__(
        self,
        *,
        planner: SupervisorPlannerPort,
        workers: dict[str, tuple[tuple[str, ...], WorkerExecutorPort]],
        kb: TenantKnowledgeBase,
        mcp: HardenedMcpRegistry,
        store: SqliteTriageStore,
        budget: TriageBudget,
        max_ping_pong: int = 2,
    ) -> None:
        self.planner = planner
        self.workers = dict(workers)
        self.kb = kb
        self.mcp = mcp
        self.store = store
        self.budget = budget
        self.max_ping_pong = max_ping_pong

    def start(self, run_id: str, tenant_id: str, role: str, goal: str) -> TriageSnapshot:
        # TODO: Run Supervisor -> Workers loop with budgets, ping-pong checks, and HITL pause.
        raise NotImplementedError("TODO: GovernedTriageOrchestrator.start")

    def resume(self, run_id: str, *, approve: bool) -> TriageSnapshot:
        # TODO: Resume idempotently after approval/rejection, executing high-impact MCP tool once.
        raise NotImplementedError("TODO: GovernedTriageOrchestrator.resume")


def evaluate_triage_suite(
    cases: list[TriageEvalCase],
    observations: list[TriageEvalObservation],
    policy: TriageEvalPolicy,
    *,
    k: int = 3,
) -> EvalReport:
    # TODO: Compute Recall@K, MRR@K, groundedness, tool accuracy, p95, and USD gate report.
    raise NotImplementedError("TODO: evaluate_triage_suite")
