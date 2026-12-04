from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

from checkpoint import SqliteTriageStore, TriageSnapshot
from knowledge import TenantKnowledgeBase
from mcp_tools import HardenedMcpRegistry
from pydantic import BaseModel, ConfigDict, Field

_EVAL_STOPWORDS = frozenset(
    {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "not"}
)
_EVAL_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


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
    expected_tool_sequence: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TriageEvalObservation:
    case_id: str
    retrieved_doc_ids: list[str]
    chosen_tool: str | None
    answer_text: str
    cited_doc_ids: list[str]
    context_snippets: dict[str, str]
    latency_ms: float
    cost_usd: Decimal
    tool_trajectory: list[str] = field(default_factory=list)


class TriageEvalPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_recall_at_k: float = Field(ge=0.0, le=1.0)
    min_mrr_at_k: float = Field(ge=0.0, le=1.0)
    min_groundedness: float = Field(ge=0.0, le=1.0)
    min_tool_accuracy: float = Field(ge=0.0, le=1.0)
    max_p95_latency_ms: float = Field(gt=0.0)
    max_total_cost_usd: Decimal = Field(gt=Decimal("0"))
    max_cost_regression_ratio: Decimal | None = Field(default=None, gt=Decimal("0"))
    min_trajectory_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)


@dataclass(frozen=True)
class EvalSummary:
    total_cases: int
    mean_recall_at_k: float
    mean_mrr_at_k: float
    mean_groundedness: float
    tool_accuracy: float
    trajectory_accuracy: float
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


def compute_groundedness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    # TODO: Fail closed on empty/hallucinated citations and score lexical overlap over _EVAL_TOKEN_RE.
    raise NotImplementedError("TODO: compute_groundedness")


def evaluate_triage_suite(
    cases: list[TriageEvalCase],
    observations: list[TriageEvalObservation],
    policy: TriageEvalPolicy,
    *,
    k: int = 3,
    baseline_cost_usd: Decimal | None = None,
) -> EvalReport:
    # TODO: Compute Recall@K, MRR@K, real groundedness, tool/trajectory accuracy, p95, and USD/regression gates.
    raise NotImplementedError("TODO: evaluate_triage_suite")
