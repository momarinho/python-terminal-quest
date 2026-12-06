# Graph Engineering: Explicit State Machine, Snapshots & Independent Verifier

Free-form ReAct loops mix planning, execution, and self-grading into one opaque prompt. **Graph Engineering** (as popularized by LangGraph) separates those phases into explicit nodes connected by deterministic edge guards:

`PLAN -> ACT -> VERIFY -> (DONE | RETRY -> ACT | FAILED)`

## Core Contracts in `state_graph.py`

### 1. Data Models
- `VerificationVerdict(passed: bool, reason: str, retryable: bool = True)`
- `StateSnapshot(step_index: int, node: str, state: dict[str, Any], next_node: str)`
- `GraphResult(final_node: Literal["DONE", "FAILED"], state: dict[str, Any], snapshots: list[StateSnapshot], retries_used: int, transitions: int)`

### 2. Isolation & Snapshot Guarantees
- **Deep-copied node inputs:** Every node (`plan_fn`, `act_fn`, `verify_fn`, `retry_fn`) receives `copy.deepcopy(state)` so mutating an input dictionary inside a node cannot corrupt earlier `StateSnapshot` entries.
- **Independent Verifier Isolation:** `verify_fn(snapshot_state)` evaluates an isolated deep copy of `state` and returns a `VerificationVerdict`. Any in-place mutations `verify_fn` makes to its argument are **discarded** and never written back to live `state`. The runner itself sets `state["verification"] = {"passed": verdict.passed, "reason": verdict.reason, "retryable": verdict.retryable}`.
- **Immutable Snapshots:** Each `StateSnapshot` stores a `copy.deepcopy(state)` at the moment of transition so later nodes cannot retroactively mutate earlier snapshots.

### 3. Edge Guards & Bounded Retries
- Optional `edge_guards: dict[tuple[str, str], Callable[[dict[str, Any]], bool]]` gates transitions `(src_node, dst_node)`. If a guard returns `False`, the runner sets `state["last_error"] = f"edge_guard_blocked:{src}->{dst}"`, records a snapshot transitioning to `"FAILED"`, and returns `GraphResult(final_node="FAILED", ...)`.
- On `VERIFY` failure:
  - If `verdict.retryable` and `retries_used < max_retries`, transition `VERIFY -> RETRY`, increment `retries_used`, run `retry_fn(copy.deepcopy(state), verdict)` if provided, and transition `RETRY -> ACT`.
  - Otherwise transition `VERIFY -> FAILED` and return `final_node="FAILED"`.
- If `transitions >= max_transitions`, set `state["last_error"] = "max_transitions_exceeded"` and return `final_node="FAILED"`.
