# Supervisor -> Workers: Typed Routing, Minimal DTOs & Ping-Pong Detection

Multi-agent architectures fail when a supervisor dumps raw conversation logs into every worker or lets two specialists bounce tasks back and forth until the budget burns out.

## FDE Production Framing & Failure Modes

In customer deployments, start with a **single-agent default** and split into a **Supervisor -> Workers** hierarchy only when prompt/tool overload degrades accuracy, subtasks parallelize cleanly, different steps benefit from distinct models, or security requires isolating untrusted-input readers from privileged tool holders.

Multi-agent harnesses rely on structured **Handoffs** (`Message + Control transfer`) using typed JSON DTOs rather than free-text chat, preventing three common production failures:

* **Context Explosion & Sub-Loop Bleed (Expensive / Forgetting Loops):** Forwarding raw transcripts and noisy intermediate tool traces bloats token spend quadratically, dilutes attention, and propagates untrusted external text across trust boundaries. Isolating worker execution inside sub-loops and returning only compact `handoff_summaries` keeps the supervisor context crisp.
* **Privilege Creep:** Giving every worker the supervisor's full toolset turns any prompt injection into a broad blast radius. Pinning `allowed_tools` per `WorkerSpec` enforces least privilege.
* **Non-Converging Chatter & Ping-Pong Loops:** Without explicit cycle detection and hop caps, two workers (`A <-> B`) or a critic loop can bounce identical requests until the entire run budget expires.

## 1. Typed Routing & Worker Registry Contract

* `RoutingDecision` (`BaseModel`, `extra="forbid"`): models supervisor choices (`action: Literal["DELEGATE", "FINISH"]`, `target_worker`, `task_goal`, `scoped_facts`, `final_answer`).
  * **Validation invariant:** `"DELEGATE"` requires non-blank `target_worker` and `task_goal`; `"FINISH"` requires non-blank `final_answer`. Violations must raise Pydantic `ValidationError`.
* `SupervisorOrchestrator(supervisor: SupervisorPort, workers: dict[str, WorkerSpec], *, max_handoffs: int = 6, max_ping_pong: int = 2, max_scoped_facts: int = 4)`:
  * **Registry invariant:** Routing `"DELEGATE"` to any worker name absent from `workers` must raise `UnknownWorkerError` before invoking any handler.

## 2. Minimal DTO Handoff & Context Isolation Invariants

* `build_worker_task(*, task_id: str, tenant_id: str, spec: WorkerSpec, decision: RoutingDecision) -> WorkerTaskDTO`:
  * Produces an immutable (`frozen=True`, `extra="forbid"`) `WorkerTaskDTO` containing only `task_id`, `tenant_id`, `goal`, bounded `scoped_facts`, and `allowed_tools`.
  * **Fact bounding invariant:** Filter out blank facts, retain at most `max_scoped_facts` items, and truncate each fact to `<= 200` characters.
  * **Least-privilege invariant:** Populate `allowed_tools` exclusively from `spec.allowed_tools` (never from model-emitted fields).
* **Sub-loop isolation invariant:** Workers return `WorkerResultDTO(worker_name, summary, artifacts, tokens_used)`. The supervisor (`SupervisorPort.route(goal, handoff_summaries, step)`) observes only compact `handoff_summaries` formatted as `f"{worker_name}: {result.summary}"`—never raw `artifacts` or another worker's intermediate traces.

## 3. Handoff Cap & Ping-Pong Escalation Invariants (`run`)

`SupervisorOrchestrator.run(tenant_id: str, goal: str) -> OrchestrationOutcome` returns `OrchestrationOutcome(status: OrchestrationStatus, final_answer, handoffs: tuple[HandoffRecord, ...], total_tokens)` where `OrchestrationStatus` is `"COMPLETED"`, `"ESCALATED_PING_PONG"`, or `"MAX_HANDOFFS_EXCEEDED"`:

* **Handoff ceiling:** Once `len(handoffs) >= max_handoffs`, any further `"DELEGATE"` decision halts immediately with `status="MAX_HANDOFFS_EXCEEDED"` without executing another worker.
* **Cycle & repeat guards (checked prior to worker execution):**
  * **Alternating ping-pong (`A -> B -> A -> B`):** Track directed transitions `(prev_worker, target_worker)` when `prev_worker is not None and target_worker != prev_worker`. If the reverse edge `(target_worker, prev_worker)` has previously occurred and the current edge `(prev_worker, target_worker)` reaches `>= max_ping_pong` occurrences, halt immediately with `status="ESCALATED_PING_PONG"`.
  * **Consecutive identical repeat:** If the same `(target_worker, task_goal.strip().lower())` signature is requested `max_ping_pong` consecutive times, halt immediately with `status="ESCALATED_PING_PONG"`.
* **Accounting invariant:** Every executed delegation appends a `HandoffRecord(step, worker_name, task, result)` and adds `result.tokens_used` into `total_tokens`.

## Recommended FDE Reading

* [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
* [Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
* [What are Multi-Agent Systems and When Should We Use Them?](https://outcomeschool.com/blog/multi-agent-systems)
