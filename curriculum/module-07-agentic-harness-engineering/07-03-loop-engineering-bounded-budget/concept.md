# Loop Engineering: Bounded Budgets, Cycle Detection & Graceful Termination

An unbounded `while True:` agent loop is a production outage waiting to happen. **Loop Engineering** wraps model turns and tool calls in deterministic resource and convergence guards so every run terminates cleanly with a structured result.

## Core Contracts in `bounded_loop.py`

### 1. `LoopTerminationReason` & `BudgetExceededError`
`LoopTerminationReason(StrEnum)` defines five terminal outcomes:
- `COMPLETED = "COMPLETED"`
- `BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"`
- `MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"`
- `CYCLE_DETECTED = "CYCLE_DETECTED"`
- `TOOL_ERROR_LIMIT = "TOOL_ERROR_LIMIT"`

### 2. `LoopBudget`
Tracks shared `max_steps: int`, `max_tokens: int`, and `max_usd: Decimal` across the entire loop (`steps_used`, `tokens_used`, `usd_spent`).
- `can_afford(*, steps: int = 1, tokens: int = 0, usd: Decimal = Decimal("0")) -> LoopTerminationReason | None`:
  - Returns `MAX_STEPS_EXCEEDED` if `steps_used + steps > max_steps`.
  - Returns `BUDGET_EXHAUSTED` if `tokens_used + tokens > max_tokens` or `usd_spent + usd > max_usd`.
  - Returns `None` when within all limits.
- `charge(*, steps: int = 1, tokens: int = 0, usd: Decimal = Decimal("0")) -> None`:
  - Checks `can_afford(...)`; if a reason is returned, raises `BudgetExceededError(reason)` without mutating counters; otherwise adds to `steps_used`, `tokens_used`, and `usd_spent`.

### 3. `RepeatDetector`
Detects non-converging tool loops using canonicalized `(tool_name, json.dumps(args, sort_keys=True, separators=(",", ":")))` signatures:
- **Consecutive repeats:** Triggers (`True`) when the same signature appears `max_consecutive_repeats + 1` times in a row (default `max_consecutive_repeats=2`, so the 3rd identical consecutive call triggers).
- **Alternating ping-pong cycles:** Triggers (`True`) when the last 4 calls form `[A, B, A, B]` with `A != B`.

### 4. `BoundedAgentLoop`
`run(planner, tool_executor) -> LoopResult`:
1. Before calling `planner`, check `budget.can_afford(steps=1)`. If not `None`, return `LoopResult` cleanly with `final_answer=None`.
2. Call `turn = planner(list(trace))`. Check `budget.can_afford(steps=1, tokens=turn.tokens, usd=turn.usd)`. If not `None`, return `LoopResult` cleanly without executing the turn. Otherwise call `budget.charge(...)`.
3. If `turn.action == "final_answer"`, record the trace event and return `LoopResult(termination_reason=COMPLETED, final_answer=turn.answer, ...)`.
4. If `turn.action == "tool_call"`, check `detector.record_and_check(...)` (returning `CYCLE_DETECTED` if triggered), then invoke `tool_executor(turn.tool_name, turn.args)`. Catch tool exceptions, increment `consecutive_errors`, and return `TOOL_ERROR_LIMIT` once `consecutive_errors >= max_consecutive_errors` (resetting on any successful tool call).
