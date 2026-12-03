# Supervisor -> Workers: Typed Routing, Minimal DTOs & Ping-Pong Detection

Multi-agent architectures fail when a supervisor dumps raw conversation logs into every worker or lets two specialists bounce tasks back and forth until the budget burns out.

## 1. Typed Routing (`RoutingDecision`) & Worker Registry

* `RoutingDecision` (Pydantic `BaseModel`, `extra="forbid"`):
  * `action: Literal["DELEGATE", "FINISH"]`
  * `target_worker: str | None = None`
  * `task_goal: str = ""`
  * `scoped_facts: list[str] = Field(default_factory=list)`
  * `final_answer: str = ""`
  * Validation: `"DELEGATE"` requires non-empty `target_worker` and `task_goal`; `"FINISH"` requires non-empty `final_answer`.
* `SupervisorOrchestrator` registers `workers: dict[str, WorkerSpec]`. Delegating to an unregistered worker must raise `UnknownWorkerError`.

## 2. Minimal DTO Handoff & Context Isolation (`WorkerTaskDTO`)

In `build_worker_task(...)`, construct a frozen `WorkerTaskDTO` (`extra="forbid"`, `frozen=True`) containing **only**:
* `task_id: str`
* `tenant_id: str`
* `goal: str`
* `scoped_facts: tuple[str, ...]` — sliced to at most `max_scoped_facts` items, each capped at `200` characters.
* `allowed_tools: tuple[str, ...]` — strictly copied from `spec.allowed_tools`.

Never pass raw supervisor transcripts, unrelated prior worker artifacts, or unrestricted tool lists inside `WorkerTaskDTO`. The supervisor itself receives only compact `handoff_summaries: tuple[str, ...]` formatted as `f"{worker_name}: {result.summary}"`.

## 3. Ping-Pong & Handoff Cap Guards (`run`)

Track handoffs inside `SupervisorOrchestrator.run(tenant_id: str, goal: str) -> OrchestrationOutcome`:

1. **Handoff Ceiling:** Before delegating, if `len(handoffs) >= max_handoffs`, return `OrchestrationOutcome(status="MAX_HANDOFFS_EXCEEDED", ...)`.
2. **Ping-Pong Detection:** Detect unproductive cycles **before** invoking the next worker:
   * **Alternating cycle (`A -> B -> A -> B`):** Track directed edges `(prev_worker, target_worker)` when `prev_worker is not None and target_worker != prev_worker`. If the reverse edge `(target_worker, prev_worker)` has already occurred AND the directed edge `(prev_worker, target_worker)` would now occur `>= max_ping_pong` times, halt immediately and return `status="ESCALATED_PING_PONG"`.
   * **Consecutive identical repeat:** If the exact same `(target_worker, normalized_goal)` (`task_goal.strip().lower()`) is requested `max_ping_pong` times consecutively, also return `status="ESCALATED_PING_PONG"`.
3. **Accumulate Tokens & Records:** Record each executed step in `handoffs: tuple[HandoffRecord, ...]` and sum `total_tokens` across all worker results.
