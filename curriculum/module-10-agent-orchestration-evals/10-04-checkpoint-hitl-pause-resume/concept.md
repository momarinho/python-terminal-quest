# Persistent Checkpointing & Idempotent HITL Pause/Resume

Long-running agent workflows cannot safely invoke high-impact actions (`refund_payment`, `revoke_api_key`, `delete_tenant_data`) in an ephemeral loop. If a container restarts while waiting for an operator, or if an approval webhook arrives twice, the backend must neither lose state nor double-execute mutations.

## FDE Production Framing & Failure Modes

In production FDE architectures, actions are gated by **reversibility and blast radius**:
* **Low impact** (read-only search, log lookup): auto-execute.
* **Medium impact** (draft creation, minor internal state): auto-execute with an audit log.
* **High impact** (payments, external communications, credential rotation, deletes): pause for **Human-in-the-Loop (HITL)** approval.

Four production anti-patterns make naive HITL unsafe:
* **Blocking Worker Threads (`input()`):** Waiting synchronously in memory ties up workers and loses all workflow state on deploy or crash. Persist the full state as a **checkpoint** in durable storage (`SqliteCheckpointStore`) and return/exit cleanly.
* **Duplicate Side Effects on Replay:** If side-effecting tool calls sit *before* or inside an unguarded replay boundary, resuming a workflow re-executes completed mutations. Place high-impact execution strictly *after* the interrupt boundary and guard every step with deterministic `action_id` tracking (`executed_action_ids`).
* **Approval Fatigue:** Rubber-stamping happens when reviewers see vague prompts. Emit exact `PendingAction` details (`action_id`, `tool_name`, `payload`) so operators can verify the exact blast radius.
* **Missing Timeout & Rejection Loops:** In full production platforms, pair durable checkpoints with approval timeouts (defaulting safely to reject/escalate) and pass structured rejection reasons back into the agent when re-planning is permitted.

## 1. Durable Checkpoint Store Contract (`SqliteCheckpointStore`)

Persist `CheckpointSnapshot` models (`run_id`, `tenant_id`, `status: RunStatus`, `next_step_index`, `completed_step_ids`, `executed_action_ids`, `results`, `pending_action: PendingAction | None`) in SQLite table `checkpoints(run_id TEXT PRIMARY KEY, snapshot_json TEXT NOT NULL, updated_at TEXT NOT NULL)`:

* `save(snapshot: CheckpointSnapshot) -> None`: atomically upserts (`commit()`) the serialized JSON snapshot for `snapshot.run_id` and records `updated_at` as a UTC ISO-8601 timestamp string.
* `load(run_id: str) -> CheckpointSnapshot`: deserializes and returns the latest stored snapshot, raising `CheckpointNotFoundError` if `run_id` does not exist.
* `close() -> None`: closes the underlying SQLite connection.

## 2. Pause-Before-Mutation Contract (`HitlWorkflowEngine.start`)

* **Fresh-run upsert invariant:** `start(run_id, tenant_id, steps) -> CheckpointSnapshot` initializes a fresh `"RUNNING"` snapshot from `next_step_index = 0` and overwrites any prior checkpoint row for `run_id` via `save()`. Callers continuing an interrupted workflow must call `resume()`, not `start()`.
* **Deterministic action identity:** Every `WorkflowStep` maps to `action_id = f"{run_id}:{step.step_id}"`.
* **Low/medium-impact progression:** Execute consecutive `high_impact=False` steps through `ToolExecutor.execute(tenant_id, step, action_id)`, persisting updated `results[step.step_id]`, `executed_action_ids`, `completed_step_ids`, and `next_step_index` after each step.
* **Pre-execution HITL interrupt:** Before invoking `executor.execute(...)` on any `high_impact=True` step whose `action_id` is absent from `executed_action_ids`, transition to `status = "WAITING_APPROVAL"` with `pending_action = PendingAction(action_id, step_id, tool_name, payload)`, persist the snapshot, and return immediately with zero execution of that step.
* **Terminal completion:** Once all steps complete without pausing, persist and return `status = "COMPLETED"` with `pending_action = None`.

## 3. Idempotent Resume Invariants (`HitlWorkflowEngine.resume`)

`resume(run_id: str, steps: list[WorkflowStep], *, approve: bool) -> CheckpointSnapshot` operates on the persisted checkpoint loaded from `SqliteCheckpointStore`:

* **Idempotent webhook replay:** If `snapshot.status == "COMPLETED"` and `approve is True`—or `snapshot.status == "REJECTED"` and `approve is False`—return `snapshot` immediately with zero additional `ToolExecutor` calls.
* **State compatibility guard:** Any other non-`"WAITING_APPROVAL"` status (such as approving an already-`"REJECTED"` run) or a missing `pending_action` must raise `InvalidResumeStateError`.
* **Rejection path (`approve=False`):** Transition to `status = "REJECTED"`, clear `pending_action = None`, persist, and return without executing the pending action.
* **Approval path (`approve=True`):**
  * **Bounds & alignment invariant:** Validate `0 <= snapshot.next_step_index < len(steps)` and `steps[snapshot.next_step_index].step_id == pending_action.step_id`, raising `InvalidResumeStateError` (never `IndexError`) on mismatch.
  * **At-most-once execution invariant:** Execute the approved step only if `pending_action.action_id` is not already in `executed_action_ids`, record its result and `action_id`, advance `next_step_index`, clear `pending_action`, persist, and continue advancing remaining steps until the next `high_impact=True` pause or `"COMPLETED"`.

## Recommended FDE Reading

* [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
* [Writing effective tools for agents — with agents — Anthropic](https://www.anthropic.com/research/writing-tools-for-agents)
* [How do Human-in-the-Loop agents work?](https://outcomeschool.com/blog/human-in-the-loop-agents)
