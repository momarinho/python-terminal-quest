# Multi-Agent Supervisor -> SubAgents, DTO Handoffs & HITL Checkpoints

Production multi-agent systems fail when they dump full conversation transcripts between agents, get stuck in `A <-> B` ping-pong chatter, or execute irreversible writes without durable Human-in-the-Loop (HITL) checkpoints.

## 1. Supervisor -> SubAgents & Typed DTO Isolation (`SupervisorOrchestrator`)

- **`RoutingDecision`**: Pydantic `ConfigDict(extra="forbid")` model with `action: Literal["DELEGATE", "FINISH"]`. `DELEGATE` requires non-empty `target_worker` and `task_goal`; `FINISH` requires non-empty `final_answer`.
- **`WorkerTaskDTO` (Context Isolation)**: `build_worker_task(...)` constructs an immutable `WorkerTaskDTO` containing only `task_id`, `tenant_id`, trimmed `goal`, `scoped_facts` (capped to `max_scoped_facts` entries, each trimmed to 200 chars), and `allowed_tools` from `WorkerSpec`.
- **Ping-Pong & Handoff Bounds**:
  - Raises `UnknownWorkerError` if `target_worker` is not registered.
  - Halts with `status="ESCALATED_PING_PONG"` if the same `(target_worker, task_goal.lower())` repeats `max_ping_pong` consecutive times OR if an alternating `A <-> B` edge (`reverse_edge >= 1` and `edge >= max_ping_pong`) is detected.
  - Halts with `status="MAX_HANDOFFS_EXCEEDED"` if `len(handoffs) >= max_handoffs` before `FINISH`.

## 2. Durable HITL Checkpointing (`SqliteCheckpointStore` & `HitlWorkflowEngine`)

- **`SqliteCheckpointStore`**: Persists `CheckpointSnapshot` JSON in SQLite (`checkpoints` table keyed by `run_id`), raising `CheckpointNotFoundError` on unknown `run_id`.
- **`HitlWorkflowEngine.start(run_id, tenant_id, steps)`**: Executes `WorkflowStep` items sequentially. When `step.high_impact=True` and `action_id = f"{run_id}:{step.step_id}"` has not yet executed, persists `status="WAITING_APPROVAL"` with `PendingAction(action_id, step_id, tool_name, payload)` and pauses cleanly.
- **`HitlWorkflowEngine.resume(run_id, steps, *, approve: bool)`**:
  - Idempotent on repeated calls: if already `"COMPLETED"` with `approve=True`, or `"REJECTED"` with `approve=False`, returns the stored snapshot without re-running tools.
  - Raises `InvalidResumeStateError` if status is incompatible or `step_id` mismatches `pending_action.step_id`.
  - On `approve=False`, transitions to `"REJECTED"` and clears `pending_action`.
  - On `approve=True`, executes the pending step once (`executed_action_ids` guard), advances `next_step_index`, and continues remaining steps until `"COMPLETED"` or the next `high_impact` pause.

## Recommended FDE Reading

- [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
- [How do Human-in-the-Loop agents work?](https://outcomeschool.com/blog/human-in-the-loop-agents)
- [What are Multi-Agent Systems and When Should We Use Them?](https://outcomeschool.com/blog/multi-agent-systems)
