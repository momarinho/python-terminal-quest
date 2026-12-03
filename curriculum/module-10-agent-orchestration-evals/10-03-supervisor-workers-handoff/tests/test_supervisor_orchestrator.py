import pytest
from orchestrator import (
    RoutingDecision,
    SupervisorOrchestrator,
    UnknownWorkerError,
    WorkerResultDTO,
    WorkerSpec,
    WorkerTaskDTO,
)
from pydantic import ValidationError


class RecordingWorker:
    def __init__(self, name: str, summary: str) -> None:
        self.name = name
        self.summary = summary
        self.received_tasks: list[WorkerTaskDTO] = []

    def execute(self, task: WorkerTaskDTO) -> WorkerResultDTO:
        self.received_tasks.append(task)
        return WorkerResultDTO(
            worker_name=self.name,
            summary=self.summary,
            artifacts={"status": "ok"},
            tokens_used=75,
        )


class ScriptedSupervisor:
    def __init__(self, decisions: list[RoutingDecision]) -> None:
        self._decisions = list(decisions)
        self.seen_summaries: list[tuple[str, ...]] = []

    def route(self, goal: str, handoff_summaries: tuple[str, ...], step: int) -> RoutingDecision:
        self.seen_summaries.append(handoff_summaries)
        return self._decisions[step - 1]


def test_typed_routing_validation_and_unknown_worker_rejection() -> None:
    with pytest.raises(ValidationError):
        RoutingDecision(action="DELEGATE", target_worker="", task_goal="check logs")

    with pytest.raises(ValidationError):
        RoutingDecision(action="FINISH", final_answer="   ")

    sup = ScriptedSupervisor(
        [RoutingDecision(action="DELEGATE", target_worker="ghost", task_goal="run audit")]
    )
    orch = SupervisorOrchestrator(sup, workers={})
    with pytest.raises(UnknownWorkerError):
        orch.run("tenant-a", "investigate latency")


def test_minimal_dto_isolates_context_and_bounds_facts() -> None:
    rag_worker = RecordingWorker("rag", "Found timeout runbook")
    ops_worker = RecordingWorker("ops", "Confirmed pod OOMKilled")
    sup = ScriptedSupervisor(
        [
            RoutingDecision(
                action="DELEGATE",
                target_worker="rag",
                task_goal="Fetch runbook facts",
                scoped_facts=["f1", "f2", "f3", "f4", "extra-dropped"],
            ),
            RoutingDecision(
                action="DELEGATE",
                target_worker="ops",
                task_goal="Inspect pod status",
                scoped_facts=["x" * 260],
            ),
            RoutingDecision(action="FINISH", final_answer="Root cause: OOMKilled."),
        ]
    )
    orch = SupervisorOrchestrator(
        sup,
        workers={
            "rag": WorkerSpec("rag", ("search_docs",), rag_worker),
            "ops": WorkerSpec("ops", ("read_pods",), ops_worker),
        },
        max_scoped_facts=4,
    )

    outcome = orch.run("tenant-alpha", "Diagnose API 503")
    assert outcome.status == "COMPLETED"
    assert outcome.final_answer == "Root cause: OOMKilled."
    assert outcome.total_tokens == 150
    assert len(rag_worker.received_tasks[0].scoped_facts) == 4
    assert rag_worker.received_tasks[0].allowed_tools == ("search_docs",)
    assert len(ops_worker.received_tasks[0].scoped_facts[0]) == 200
    assert ops_worker.received_tasks[0].allowed_tools == ("read_pods",)
    # Ops worker never sees raw rag artifacts; supervisor only sees compact summaries
    assert sup.seen_summaries[1] == ("rag: Found timeout runbook",)


def test_ping_pong_detection_and_handoff_cap() -> None:
    worker_a = RecordingWorker("triage", "Need billing check")
    worker_b = RecordingWorker("billing", "Need triage check")
    ping_pong_sup = ScriptedSupervisor(
        [
            RoutingDecision(action="DELEGATE", target_worker="triage", task_goal="Inspect ticket"),
            RoutingDecision(action="DELEGATE", target_worker="billing", task_goal="Check invoice"),
            RoutingDecision(action="DELEGATE", target_worker="triage", task_goal="Re-check ticket"),
            RoutingDecision(action="DELEGATE", target_worker="billing", task_goal="Re-check invoice"),
            RoutingDecision(action="FINISH", final_answer="Should not reach here"),
        ]
    )
    orch = SupervisorOrchestrator(
        ping_pong_sup,
        workers={
            "triage": WorkerSpec("triage", ("read_ticket",), worker_a),
            "billing": WorkerSpec("billing", ("read_invoice",), worker_b),
        },
        max_handoffs=8,
        max_ping_pong=2,
    )
    outcome = orch.run("tenant-b", "Resolve billing dispute")
    assert outcome.status == "ESCALATED_PING_PONG"
    assert len(outcome.handoffs) == 3

    capped_sup = ScriptedSupervisor(
        [
            RoutingDecision(action="DELEGATE", target_worker="triage", task_goal="step 1"),
            RoutingDecision(action="DELEGATE", target_worker="billing", task_goal="step 2"),
            RoutingDecision(action="DELEGATE", target_worker="triage", task_goal="step 3"),
        ]
    )
    capped = SupervisorOrchestrator(
        capped_sup,
        workers={
            "triage": WorkerSpec("triage", ("read_ticket",), worker_a),
            "billing": WorkerSpec("billing", ("read_invoice",), worker_b),
        },
        max_handoffs=2,
        max_ping_pong=5,
    )
    cap_outcome = capped.run("tenant-b", "Capped run")
    assert cap_outcome.status == "MAX_HANDOFFS_EXCEEDED"
    assert len(cap_outcome.handoffs) == 2
