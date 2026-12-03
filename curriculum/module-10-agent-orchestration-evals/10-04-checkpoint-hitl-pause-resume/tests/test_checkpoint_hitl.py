from pathlib import Path

import pytest
from checkpoint_hitl import (
    CheckpointNotFoundError,
    HitlWorkflowEngine,
    InvalidResumeStateError,
    SqliteCheckpointStore,
    WorkflowStep,
)


class SpyExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    def execute(self, tenant_id: str, step: WorkflowStep, action_id: str) -> str:
        self.calls.append((tenant_id, step.step_id, action_id))
        return f"{step.tool_name}:ok:{step.step_id}"


def _sample_steps() -> list[WorkflowStep]:
    return [
        WorkflowStep("s1-read", "fetch_logs", {"service": "billing"}, high_impact=False),
        WorkflowStep("s2-refund", "issue_refund", {"invoice": "inv-99"}, high_impact=True),
        WorkflowStep("s3-notify", "send_receipt", {"invoice": "inv-99"}, high_impact=False),
    ]


def test_pauses_before_high_impact_and_resumes_across_restarts_idempotently(tmp_path: Path) -> None:
    db_file = tmp_path / "hitl.db"
    steps = _sample_steps()

    exec_first = SpyExecutor()
    store_first = SqliteCheckpointStore(db_file)
    engine_first = HitlWorkflowEngine(store_first, exec_first)

    paused = engine_first.start("run-100", "tenant-acme", steps)
    assert paused.status == "WAITING_APPROVAL"
    assert paused.completed_step_ids == ["s1-read"]
    assert paused.pending_action is not None
    assert paused.pending_action.step_id == "s2-refund"
    assert paused.pending_action.action_id == "run-100:s2-refund"
    assert len(exec_first.calls) == 1
    store_first.close()

    # Simulate process restart with a brand new SqliteCheckpointStore + Engine
    exec_second = SpyExecutor()
    store_second = SqliteCheckpointStore(db_file)
    engine_second = HitlWorkflowEngine(store_second, exec_second)

    resumed = engine_second.resume("run-100", steps, approve=True)
    assert resumed.status == "COMPLETED"
    assert resumed.pending_action is None
    assert resumed.completed_step_ids == ["s1-read", "s2-refund", "s3-notify"]
    assert exec_second.calls == [
        ("tenant-acme", "s2-refund", "run-100:s2-refund"),
        ("tenant-acme", "s3-notify", "run-100:s3-notify"),
    ]

    # Duplicate approval callback must be strictly idempotent (zero extra calls)
    replayed = engine_second.resume("run-100", steps, approve=True)
    assert replayed.status == "COMPLETED"
    assert len(exec_second.calls) == 2
    store_second.close()


def test_rejection_aborts_without_executing_high_impact_and_missing_raises(tmp_path: Path) -> None:
    db_file = tmp_path / "hitl_reject.db"
    steps = _sample_steps()
    executor = SpyExecutor()
    store = SqliteCheckpointStore(db_file)
    engine = HitlWorkflowEngine(store, executor)

    with pytest.raises(CheckpointNotFoundError):
        store.load("does-not-exist")

    paused = engine.start("run-200", "tenant-beta", steps)
    assert paused.status == "WAITING_APPROVAL"

    rejected = engine.resume("run-200", steps, approve=False)
    assert rejected.status == "REJECTED"
    assert rejected.pending_action is None
    assert executor.calls == [("tenant-beta", "s1-read", "run-200:s1-read")]

    # Idempotent rejection replay succeeds, while approving after rejection raises
    assert engine.resume("run-200", steps, approve=False).status == "REJECTED"
    with pytest.raises(InvalidResumeStateError):
        engine.resume("run-200", steps, approve=True)
    store.close()
