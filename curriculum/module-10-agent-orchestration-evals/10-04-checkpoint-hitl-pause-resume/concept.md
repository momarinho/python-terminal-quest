# Persistent Checkpointing & Idempotent HITL Pause/Resume

Long-running agent workflows cannot safely invoke high-impact actions (`refund_payment`, `revoke_api_key`, `delete_tenant_data`) in an ephemeral loop. If a container restarts while waiting for an operator, or if an approval webhook arrives twice, the backend must neither lose state nor double-execute mutations.

## 1. Durable Checkpoint Store (`SqliteCheckpointStore`)

Store serialized `CheckpointSnapshot` JSON in SQLite (`checkpoints(run_id TEXT PRIMARY KEY, snapshot_json TEXT NOT NULL, updated_at TEXT NOT NULL)`):
* `save(snapshot: CheckpointSnapshot) -> None` upserts the snapshot atomically (`commit()`).
* `load(run_id: str) -> CheckpointSnapshot` parses and returns the stored model, or raises `CheckpointNotFoundError` if `run_id` is absent.
* `close() -> None` closes the underlying SQLite connection.

## 2. Pausing Before High-Impact Steps (`HitlWorkflowEngine.start`)

* Deterministic action key: `action_id = f"{run_id}:{step.step_id}"`.
* Execute consecutive `high_impact=False` steps via `executor.execute(tenant_id, step, action_id)`, recording `results[step.step_id]`, `executed_action_ids`, `completed_step_ids`, and advancing `next_step_index` while persisting snapshots.
* Before any `high_impact=True` step whose `action_id` is not yet in `executed_action_ids`:
  * Set `status = "WAITING_APPROVAL"` and `pending_action = PendingAction(action_id=action_id, step_id=step.step_id, tool_name=step.tool_name, payload=dict(step.payload))`.
  * Persist the snapshot and return immediately **without** calling `executor.execute(...)` for that step.
* If all steps complete without pausing, persist and return `status = "COMPLETED"`.

## 3. Idempotent Resume (`HitlWorkflowEngine.resume`)

`resume(run_id: str, steps: list[WorkflowStep], *, approve: bool) -> CheckpointSnapshot`:

1. Load the latest snapshot from `SqliteCheckpointStore`.
2. **Idempotent replay protection:**
   * If `snapshot.status == "COMPLETED"` and `approve is True`, return `snapshot` immediately without executing any step again.
   * If `snapshot.status == "REJECTED"` and `approve is False`, return `snapshot` immediately.
   * If `snapshot.status != "WAITING_APPROVAL"` or `snapshot.pending_action is None`, raise `InvalidResumeStateError`.
3. **Rejection (`approve=False`):**
   * Set `status = "REJECTED"`, clear `pending_action = None`, save, and return (never running the pending action).
4. **Approval (`approve=True`):**
   * Verify `steps[snapshot.next_step_index].step_id == pending_action.step_id` (else raise `InvalidResumeStateError`).
   * Execute the approved step only if `pending_action.action_id` is not in `executed_action_ids`, record output + `action_id`, advance `next_step_index`, clear `pending_action`, persist, and continue remaining steps (pausing again if another `high_impact=True` step is reached, or finishing as `"COMPLETED"`).
