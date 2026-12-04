# Deterministic State Machine & Global Budgets

Unbounded `while True:` agent loops turn transient verification failures into runaway bills. Because an LLM is stateless and executes zero tools on its own, production reliability comes from **loop engineering** inside a deterministic harness: an **explicit finite-state machine** paired with an **atomic global budget ledger**.

## FDE Production Framing & Failure Modes

Every agent turn follows `Think (LLM) -> Act (Harness executes tool) -> Observe (Harness appends trimmed result)`. In production deployments, relying solely on the model's self-reported completion (`is_done`) creates three classic failure modes:

* **The Lying Loop:** The model claims the task is complete even though tests, schemas, or invariants failed. Never trust `is_done` on faith—enforce a deterministic `VERIFY` phase before transitioning to `DONE`, and feed verification failures back into context (`VERIFY -> PLAN`) so the loop self-corrects.
* **Infinite Re-Planning / Endless Loops:** ReAct pays for a heavy reasoning call on every step, whereas Plan-and-Execute plans upfront and re-plans on failure—but both can spiral if re-planning is uncapped. Binding `max_verify_cycles` alongside hard code safety stops (`max_steps`, `max_tokens`, `max_usd`) guarantees termination even when an LLM refuses to converge.
* **Partial-Charge & Float-Drift Leaks:** Using binary `float` for USD metering or charging counters *after* budget checks fail corrupts spend telemetry and lets multi-step retries overshoot customer caps.

## 1. Phase Transition Contract (`ALLOWED_TRANSITIONS`)

Model execution phases explicitly via `AgentPhase` (`"PLAN"`, `"ACT"`, `"VERIFY"`, `"DONE"`, `"HALTED"`):

* `"PLAN"` may transition to `"ACT"`, `"DONE"`, or `"HALTED"`.
* `"ACT"` may transition to `"VERIFY"` or `"HALTED"`.
* `"VERIFY"` may transition to `"PLAN"`, `"DONE"`, or `"HALTED"`.
* `"DONE"` and `"HALTED"` are **terminal** phases (`frozenset()`): no outbound transitions are permitted.

**Invariant:** Any transition outside `ALLOWED_TRANSITIONS`—whether proposed by a handler during execution or invoked via `AgentStateMachine.transition(...)`—must raise `InvalidTransitionError` without altering `self.phase` or `self.history`.

## 2. Atomic Global Budget Contract (`GlobalBudget` & `BudgetLedger`)

* `GlobalBudget` (`BaseModel`, `extra="forbid"`): enforces hard ceilings `max_steps >= 1`, `max_tokens >= 1`, and `max_usd: Decimal > 0`.
* `BudgetLedger`: initializes `steps_used = 0`, `tokens_used = 0`, and `usd_spent = Decimal("0")` (exact `Decimal` arithmetic throughout—never binary `float`), and exposes `remaining_steps`, `remaining_tokens`, and `remaining_usd` properties.
* `can_afford(steps: int, tokens: int, cost_usd: Decimal) -> HaltReason | None`:
  * **Input invariant:** Negative `steps`, `tokens`, or `cost_usd` must raise `ValueError`.
  * **Precedence invariant:** Checks ceilings in order—steps (`"STEP_BUDGET_EXCEEDED"`), tokens (`"TOKEN_BUDGET_EXCEEDED"`), then USD (`"USD_BUDGET_EXCEEDED"`)—returning the first breached `HaltReason` or `None` if affordable.
* `consume(steps: int, tokens: int, cost_usd: Decimal) -> None`:
  * **Atomicity invariant:** If `can_afford(...)` returns a `HaltReason`, raise `BudgetExceededError(reason)` with **zero mutation** to `steps_used`, `tokens_used`, or `usd_spent`. Only when all three ceilings hold may all three counters advance together.

## 3. State Machine Execution Invariants (`AgentStateMachine`)

`AgentStateMachine(budget: GlobalBudget, handler: PhaseHandler)` orchestrates `PhaseHandler` (`on_plan`, `on_act`, `on_verify`) returning `PhaseOutput(next_phase, summary, tokens_used, cost_usd)` and records `TransitionRecord` entries into `RunResult(final_phase, halt_reason, steps_used, tokens_used, usd_spent, remaining_steps, remaining_tokens, remaining_usd, history)`.

* **Initialization & context:** `run(goal: str, *, max_verify_cycles: int = 3) -> RunResult` requires `max_verify_cycles >= 1`, starts in `"PLAN"` with `context = {"goal": goal}`, and passes `(context, step)` (1-based `step = ledger.steps_used + 1`) to the active phase callback.
* **Pre-dispatch step guard:** Before calling a handler, verify at least `1` step remains in `BudgetLedger`; if not, transition to `"HALTED"` with `halt_reason = "STEP_BUDGET_EXCEEDED"`.
* **Non-overshoot charging:** Charge every handler invocation via `ledger.consume(steps=1, tokens=output.tokens_used, cost_usd=output.cost_usd)`. If `BudgetExceededError` is raised, transition to `"HALTED"` with `halt_reason = exc.reason` so `RunResult` never exceeds configured ceilings.
* **Illegal transition rejection:** Validate `output.next_phase` against `ALLOWED_TRANSITIONS[self.phase]`, raising `InvalidTransitionError` on illegal jumps (such as `"PLAN" -> "VERIFY"`).
* **Bounded verification retries:** Count `"VERIFY" -> "PLAN"` failure cycles; upon reaching `max_verify_cycles` failures, halt cleanly with `final_phase = "HALTED"` and `halt_reason = "VERIFICATION_EXHAUSTED"` instead of cycling again.
* **Completion:** Transitioning to `"DONE"` terminates the run with `halt_reason = "COMPLETED"`.

## Recommended FDE Reading

* [Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
* [Semantic Conventions for GenAI Agent & Framework Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)
* [What is Loop Engineering?](https://outcomeschool.com/blog/what-is-loop-engineering)
