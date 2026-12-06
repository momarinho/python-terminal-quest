from __future__ import annotations

from pathlib import Path

import pytest
from orchestration_hitl import (
    CheckpointNotFoundError,
    HitlWorkflowEngine,
    InvalidResumeStateError,
    RoutingDecision,
    SqliteCheckpointStore,
    SupervisorOrchestrator,
    UnknownWorkerError,
    WorkerResultDTO,
    WorkerSpec,
    WorkerTaskDTO,
    WorkflowStep,
)


def test_supervisor_orchestrator_dto_isolation_and_ping_pong() -> None:
    seen_tasks: list[WorkerTaskDTO] = []

    class FakeWorker:
        def __init__(self, name: str) -> None:
            self.name = name

        def execute(self, task: WorkerTaskDTO) -> WorkerResultDTO:
            seen_tasks.append(task)
            return WorkerResultDTO(worker_name=self.name, summary=f"{self.name}-ok", tokens_used=25)

    workers = {
        "researcher": WorkerSpec(name="researcher", allowed_tools=("kb_search",), handler=FakeWorker("researcher")),
        "responder": WorkerSpec(name="responder", allowed_tools=("draft_reply",), handler=FakeWorker("responder")),
    }

    class HappySupervisor:
        def route(self, goal: str, handoff_summaries: tuple[str, ...], step: int) -> RoutingDecision:
            if step == 1:
                return RoutingDecision(
                    action="DELEGATE",
                    target_worker="researcher",
                    task_goal="Check SLA",
                    scoped_facts=["f1", "f2", "f3", "f4"],
                )
            return RoutingDecision(action="FINISH", final_answer=f"Done: {handoff_summaries[-1]}")

    orch = SupervisorOrchestrator(HappySupervisor(), workers, max_scoped_facts=2)
    outcome = orch.run("acme", "Resolve SLA ticket")
    assert outcome.status == "COMPLETED"
    assert outcome.total_tokens == 25
    assert seen_tasks[0].scoped_facts == ("f1", "f2")
    assert seen_tasks[0].allowed_tools == ("kb_search",)

    class PingPongSupervisor:
        def route(self, goal: str, handoff_summaries: tuple[str, ...], step: int) -> RoutingDecision:
            target = "researcher" if step % 2 == 1 else "responder"
            return RoutingDecision(action="DELEGATE", target_worker=target, task_goal=f"bounce-{step}")

    ping_outcome = SupervisorOrchestrator(PingPongSupervisor(), workers, max_ping_pong=2).run("acme", "Bounce")
    assert ping_outcome.status == "ESCALATED_PING_PONG"

    class BadWorkerSupervisor:
        def route(self, goal: str, handoff_summaries: tuple[str, ...], step: int) -> RoutingDecision:
            return RoutingDecision(action="DELEGATE", target_worker="ghost", task_goal="Missing")

    with pytest.raises(UnknownWorkerError):
        SupervisorOrchestrator(BadWorkerSupervisor(), workers).run("acme", "Missing worker")


def test_hitl_checkpoint_pause_resume_idempotency_and_rejection(tmp_path: Path) -> None:
    db_file = tmp_path / "hitl.db"
    executed: list[str] = []

    class RecordingExecutor:
        def execute(self, tenant_id: str, step: WorkflowStep, action_id: str) -> str:
            executed.append(action_id)
            return f"{tenant_id}:{step.tool_name}:ok"

    steps = [
        WorkflowStep(step_id="s1", tool_name="read_ticket", payload={"id": "T-1"}, high_impact=False),
        WorkflowStep(step_id="s2", tool_name="issue_refund", payload={"amount": "25.00"}, high_impact=True),
        WorkflowStep(step_id="s3", tool_name="close_ticket", payload={"id": "T-1"}, high_impact=False),
    ]

    store = SqliteCheckpointStore(db_file)
    engine = HitlWorkflowEngine(store, RecordingExecutor())
    paused = engine.start("run-1", "acme", steps)
    assert paused.status == "WAITING_APPROVAL"
    assert paused.pending_action is not None
    assert paused.pending_action.step_id == "s2"
    assert executed == ["run-1:s1"]
    store.close()

    # Reopen store to verify durability across process restarts
    reopened = SqliteCheckpointStore(db_file)
    resumed_engine = HitlWorkflowEngine(reopened, RecordingExecutor())
    completed = resumed_engine.resume("run-1", steps, approve=True)
    assert completed.status == "COMPLETED"
    assert completed.completed_step_ids == ["s1", "s2", "s3"]
    assert executed == ["run-1:s1", "run-1:s2", "run-1:s3"]

    # Idempotent duplicate approval does not re-execute
    completed_again = resumed_engine.resume("run-1", steps, approve=True)
    assert completed_again.status == "COMPLETED"
    assert executed == ["run-1:s1", "run-1:s2", "run-1:s3"]

    # Rejection path
    paused_2 = resumed_engine.start("run-2", "acme", steps)
    assert paused_2.status == "WAITING_APPROVAL"
    rejected = resumed_engine.resume("run-2", steps, approve=False)
    assert rejected.status == "REJECTED"
    assert resumed_engine.resume("run-2", steps, approve=False).status == "REJECTED"

    with pytest.raises(InvalidResumeStateError):
        resumed_engine.resume("run-2", steps, approve=True)

    with pytest.raises(CheckpointNotFoundError):
        reopened.load("missing-run")

    reopened.close()
