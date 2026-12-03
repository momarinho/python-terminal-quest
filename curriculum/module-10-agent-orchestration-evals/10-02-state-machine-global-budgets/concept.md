# Deterministic State Machine & Global Budgets

Unbounded `while True:` agent loops turn transient verification failures into runaway bills. Production orchestrators use an **explicit finite-state machine** paired with an **atomic global budget ledger**.

## 1. Allowed State Transitions (`ALLOWED_TRANSITIONS`)

Model phases explicitly using `AgentPhase`:

* `"PLAN"` -> `{"ACT", "DONE", "HALTED"}`
* `"ACT"` -> `{"VERIFY", "HALTED"}`
* `"VERIFY"` -> `{"PLAN", "DONE", "HALTED"}`
* `"DONE"` -> `set()` (terminal)
* `"HALTED"` -> `set()` (terminal)

Any transition outside `ALLOWED_TRANSITIONS` (such as `"PLAN" -> "VERIFY"` or moving out of `"DONE"` / `"HALTED"`) must raise `InvalidTransitionError`.

## 2. Exact `GlobalBudget` & `BudgetLedger`

* `GlobalBudget` (Pydantic `BaseModel` with `extra="forbid"`):
  * `max_steps: int` (`>= 1`)
  * `max_tokens: int` (`>= 1`)
  * `max_usd: Decimal` (`> 0`)
* `BudgetLedger`:
  * Tracks `steps_used: int = 0`, `tokens_used: int = 0`, and `usd_spent: Decimal = Decimal("0")` (always use `Decimal`, never binary `float`).
  * `can_afford(steps: int, tokens: int, cost_usd: Decimal) -> HaltReason | None`:
    * Raises `ValueError` if `steps < 0`, `tokens < 0`, or `cost_usd < 0`.
    * Checks in order:
      1. `steps_used + steps > budget.max_steps` -> `"STEP_BUDGET_EXCEEDED"`
      2. `tokens_used + tokens > budget.max_tokens` -> `"TOKEN_BUDGET_EXCEEDED"`
      3. `usd_spent + cost_usd > budget.max_usd` -> `"USD_BUDGET_EXCEEDED"`
      4. Otherwise returns `None`.
  * `consume(steps: int, tokens: int, cost_usd: Decimal) -> None`:
    * Calls `can_afford(...)`. If a `HaltReason` is returned, raises `BudgetExceededError(reason)` **without mutating** `steps_used`, `tokens_used`, or `usd_spent`.
    * Otherwise updates all three counters atomically.
  * Expose `remaining_steps`, `remaining_tokens`, and `remaining_usd` properties.

## 3. `AgentStateMachine` Execution (`run`)

`AgentStateMachine(budget: GlobalBudget, handler: PhaseHandler)` drives `PLAN -> ACT -> VERIFY -> DONE`:

1. Initialize `phase = "PLAN"`, `context = {"goal": goal}`, and `verify_failures = 0`.
2. Before running the handler for the current phase:
   * Check `ledger.can_afford(steps=1, tokens=0, cost_usd=Decimal("0"))`. If `"STEP_BUDGET_EXCEEDED"`, transition to `"HALTED"` with `halt_reason = "STEP_BUDGET_EXCEEDED"` and stop.
3. Dispatch to `handler.on_plan(context, step)` / `on_act(...)` / `on_verify(...)` (where `step = ledger.steps_used + 1`), receiving a `PhaseOutput(next_phase, summary, tokens_used, cost_usd)`.
4. Charge `ledger.consume(steps=1, tokens=output.tokens_used, cost_usd=output.cost_usd)`.
   * If `BudgetExceededError` is raised, transition `self.phase -> "HALTED"` with `halt_reason = exc.reason` and stop cleanly.
5. Validate `output.next_phase in ALLOWED_TRANSITIONS[self.phase]` (raise `InvalidTransitionError` on illegal jumps).
6. If `self.phase == "VERIFY"` and `output.next_phase == "PLAN"`:
   * Increment `verify_failures`. If `verify_failures >= max_verify_cycles`, transition `"VERIFY" -> "HALTED"` with `halt_reason = "VERIFICATION_EXHAUSTED"` and stop.
7. Otherwise transition to `output.next_phase`, record a `TransitionRecord` in `history`, and if `"DONE"`, stop with `halt_reason = "COMPLETED"`.
8. Return a `RunResult` containing `final_phase`, `halt_reason`, `steps_used`, `tokens_used`, `usd_spent`, `remaining_steps`, `remaining_tokens`, `remaining_usd`, and `history`.
