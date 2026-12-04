from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

from checkpoint import PendingMcpAction, SqliteTriageStore, TriageSnapshot
from knowledge import TenantKnowledgeBase
from mcp_tools import CallerContext, HardenedMcpRegistry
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

    def _edge_history(self, summaries: list[str]) -> tuple[str | None, Counter[tuple[str, str]]]:
        workers_seq = [entry.split(":", 1)[0].strip() for entry in summaries if ":" in entry]
        counts: Counter[tuple[str, str]] = Counter()
        for prev, curr in zip(workers_seq, workers_seq[1:], strict=False):
            if prev != curr:
                counts[(prev, curr)] += 1
        prev_worker = workers_seq[-1] if workers_seq else None
        return prev_worker, counts

    def _drive(self, snapshot: TriageSnapshot) -> TriageSnapshot:
        while True:
            if snapshot.steps_used + 1 > self.budget.max_steps:
                snapshot.status = "HALTED_BUDGET"
                snapshot.final_answer = "Halted: step budget exceeded."
                self.store.save(snapshot)
                return snapshot

            decision = self.planner.next_decision(
                snapshot.goal,
                tuple(snapshot.handoff_summaries),
                snapshot.steps_used + 1,
            )
            cost = (
                Decimal(str(decision.cost_usd))
                if not isinstance(decision.cost_usd, Decimal)
                else decision.cost_usd
            )
            if (
                snapshot.tokens_used + decision.tokens_used > self.budget.max_tokens
                or snapshot.usd_spent + cost > self.budget.max_usd
            ):
                snapshot.status = "HALTED_BUDGET"
                snapshot.final_answer = "Halted: token or USD budget exceeded."
                self.store.save(snapshot)
                return snapshot

            snapshot.steps_used += 1
            snapshot.tokens_used += decision.tokens_used
            snapshot.usd_spent += cost

            if decision.action == "FINISH":
                snapshot.status = "COMPLETED"
                snapshot.final_answer = decision.final_answer
                snapshot.citations = list(decision.cited_doc_ids)
                self.store.save(snapshot)
                return snapshot

            worker_name = (decision.worker_name or "").strip()
            if worker_name not in self.workers:
                raise ValueError(f"Unknown worker: {worker_name!r}")

            prev_worker, edge_counts = self._edge_history(snapshot.handoff_summaries)
            if prev_worker is not None and prev_worker != worker_name:
                edge = (prev_worker, worker_name)
                reverse_edge = (worker_name, prev_worker)
                if edge_counts[reverse_edge] >= 1 and edge_counts[edge] + 1 >= self.max_ping_pong:
                    snapshot.status = "ESCALATED_PING_PONG"
                    snapshot.final_answer = (
                        f"Escalated: ping-pong loop between '{prev_worker}' and '{worker_name}'."
                    )
                    self.store.save(snapshot)
                    return snapshot

            if decision.tool_name and self.mcp.is_high_impact(decision.tool_name):
                action_id = f"{snapshot.run_id}:step-{snapshot.steps_used}:{decision.tool_name}"
                if action_id not in snapshot.executed_action_ids:
                    snapshot.status = "WAITING_APPROVAL"
                    snapshot.pending_action = PendingMcpAction(
                        action_id=action_id,
                        step=snapshot.steps_used,
                        worker_name=worker_name,
                        tool_name=decision.tool_name,
                        args=dict(decision.tool_args or {}),
                    )
                    self.store.save(snapshot)
                    return snapshot

            allowed_tools, worker_port = self.workers[worker_name]
            bounded_facts = tuple(
                fact.strip()[:180] for fact in decision.scoped_facts[:3] if fact.strip()
            )
            handoff = WorkerHandoffDTO(
                task_id=f"{snapshot.run_id}:step-{snapshot.steps_used}",
                tenant_id=snapshot.tenant_id,
                role=snapshot.role,
                goal=decision.task_goal,
                scoped_facts=bounded_facts,
                allowed_tools=allowed_tools,
            )
            summary = worker_port.run(handoff, self.kb, self.mcp)
            snapshot.handoff_summaries.append(f"{worker_name}: {summary[:160]}")
            self.store.save(snapshot)

    def start(self, run_id: str, tenant_id: str, role: str, goal: str) -> TriageSnapshot:
        snapshot = TriageSnapshot(
            run_id=run_id,
            tenant_id=tenant_id,
            role=role,
            goal=goal,
            status="RUNNING",
        )
        self.store.save(snapshot)
        return self._drive(snapshot)

    def resume(self, run_id: str, *, approve: bool) -> TriageSnapshot:
        snapshot = self.store.load(run_id)
        if snapshot.status == "COMPLETED" and approve:
            return snapshot
        if snapshot.status == "REJECTED" and not approve:
            return snapshot
        if snapshot.status != "WAITING_APPROVAL" or snapshot.pending_action is None:
            raise RuntimeError(f"Cannot resume run '{run_id}' from status={snapshot.status}")

        if not approve:
            snapshot.status = "REJECTED"
            snapshot.pending_action = None
            snapshot.final_answer = "High-impact MCP action rejected by reviewer."
            self.store.save(snapshot)
            return snapshot

        pending = snapshot.pending_action
        if pending.action_id not in snapshot.executed_action_ids:
            output = self.mcp.call(
                pending.tool_name,
                pending.args,
                CallerContext(tenant_id=snapshot.tenant_id, actor_id=pending.worker_name),
            )
            snapshot.executed_action_ids.append(pending.action_id)
            snapshot.handoff_summaries.append(f"{pending.worker_name}: {output[:160]}")

        snapshot.pending_action = None
        snapshot.status = "RUNNING"
        self.store.save(snapshot)
        return self._drive(snapshot)


def _tokenize_eval(text: str) -> set[str]:
    return {tok for tok in _EVAL_TOKEN_RE.findall(text.lower()) if tok not in _EVAL_STOPWORDS}


def compute_groundedness(
    answer_text: str,
    cited_doc_ids: list[str],
    context_snippets: dict[str, str],
) -> float:
    if not cited_doc_ids:
        return 0.0
    if any(doc_id not in context_snippets for doc_id in cited_doc_ids):
        return 0.0
    answer_tokens = _tokenize_eval(answer_text)
    if not answer_tokens:
        return 0.0
    cited_text = " ".join(context_snippets[doc_id] for doc_id in cited_doc_ids)
    cited_tokens = _tokenize_eval(cited_text)
    return round(len(answer_tokens & cited_tokens) / len(answer_tokens), 4)


def evaluate_triage_suite(
    cases: list[TriageEvalCase],
    observations: list[TriageEvalObservation],
    policy: TriageEvalPolicy,
    *,
    k: int = 3,
    baseline_cost_usd: Decimal | None = None,
) -> EvalReport:
    if not cases or k < 1 or len(cases) != len(observations):
        raise ValueError("Invalid eval suite inputs")

    obs_by_id = {obs.case_id: obs for obs in observations}
    if len(obs_by_id) != len(observations):
        raise ValueError("Duplicate case_id in observations")

    recalls: list[float] = []
    mrrs: list[float] = []
    grounded_scores: list[float] = []
    tool_hits = 0
    trajectory_hits = 0
    latencies: list[float] = []
    total_cost = Decimal("0")

    for case in cases:
        obs = obs_by_id.get(case.case_id)
        if obs is None:
            raise ValueError(f"Missing observation for {case.case_id}")
        if not case.expected_doc_ids:
            raise ValueError(f"expected_doc_ids must not be empty for {case.case_id}")
        expected = set(case.expected_doc_ids)
        top_k = obs.retrieved_doc_ids[:k]
        recalls.append(len(expected & set(top_k)) / len(expected))
        mrr = 0.0
        for rank, doc_id in enumerate(top_k, start=1):
            if doc_id in expected:
                mrr = 1.0 / rank
                break
        mrrs.append(mrr)
        grounded_scores.append(
            compute_groundedness(obs.answer_text, obs.cited_doc_ids, obs.context_snippets)
        )
        if obs.chosen_tool == case.expected_tool:
            tool_hits += 1
        if case.expected_tool_sequence:
            if obs.tool_trajectory == case.expected_tool_sequence:
                trajectory_hits += 1
        elif obs.chosen_tool == case.expected_tool:
            trajectory_hits += 1
        latencies.append(obs.latency_ms)
        total_cost += (
            Decimal(str(obs.cost_usd)) if not isinstance(obs.cost_usd, Decimal) else obs.cost_usd
        )

    total = len(cases)
    ordered_latencies = sorted(latencies)
    p95_rank = max(1, math.ceil(0.95 * total))
    summary = EvalSummary(
        total_cases=total,
        mean_recall_at_k=round(sum(recalls) / total, 4),
        mean_mrr_at_k=round(sum(mrrs) / total, 4),
        mean_groundedness=round(sum(grounded_scores) / total, 4),
        tool_accuracy=round(tool_hits / total, 4),
        trajectory_accuracy=round(trajectory_hits / total, 4),
        p95_latency_ms=round(ordered_latencies[p95_rank - 1], 4),
        total_cost_usd=total_cost,
    )

    failed_gates: list[str] = []
    if summary.mean_recall_at_k < policy.min_recall_at_k:
        failed_gates.append("recall_at_k")
    if summary.mean_mrr_at_k < policy.min_mrr_at_k:
        failed_gates.append("mrr_at_k")
    if summary.mean_groundedness < policy.min_groundedness:
        failed_gates.append("groundedness")
    if summary.tool_accuracy < policy.min_tool_accuracy:
        failed_gates.append("tool_accuracy")
    if summary.trajectory_accuracy < policy.min_trajectory_accuracy:
        failed_gates.append("trajectory_accuracy")
    if summary.p95_latency_ms > policy.max_p95_latency_ms:
        failed_gates.append("p95_latency_ms")
    if summary.total_cost_usd > policy.max_total_cost_usd:
        failed_gates.append("max_total_cost_usd")
    if (
        baseline_cost_usd is not None
        and policy.max_cost_regression_ratio is not None
        and summary.total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio
    ):
        failed_gates.append("cost_regression")

    return EvalReport(
        passed=len(failed_gates) == 0,
        failed_gates=tuple(failed_gates),
        summary=summary,
    )
