# Bug Hunt: Runaway Tool Loops, Context Explosion & Retry Budget Bypass

Inspect `incident.log` and `orchestrator.py`. There are **no stub markers**—this orchestrator already handles clean single-pass runs, yet three production incidents occurred under transient failures and multi-step handoffs.

## Incident Root Causes & Fix Contract (`orchestrator.py`)

Preserve the public classes (`BudgetTracker`, `WorkerHandoffDTO`, `OrchestratorResult`, `AgentOrchestrator`) and fix all three bugs:

1. **Infinite Tool-Call Loop (`AgentOrchestrator.run`)**:
   * `run()` currently loops without capping repeated identical tool invocations or enforcing `max_steps` cleanly when tools fail or repeat.
   * Track canonical `(tool_name, json.dumps(args, sort_keys=True))` calls across the run. If the same `(tool_name, args)` pair is invoked more than `max_duplicate_tool_calls` (default `2`)—i.e., on the 3rd attempt (`count > max_duplicate_tool_calls`)—**halt before calling the tool** and return `OrchestratorResult(status="HALTED_LOOP", ...)`.
   * Also enforce `steps >= max_steps` by returning `OrchestratorResult(status="HALTED_STEP_LIMIT", ...)`.

2. **Context Explosion on Worker Handoff (`build_handoff`)**:
   * `build_handoff(...)` currently copies the entire raw `transcript` and unbounded `tool_outputs` into `WorkerHandoffDTO.context_items`, causing quadratic token growth.
   * Isolate the handoff payload: store only compact step summaries (e.g., `tool:<name>:ok (chars=...)` instead of embedding raw tool output blobs into handoff context), and ensure `WorkerHandoffDTO.context_items` contains **at most `max_handoff_items`** (default `3`) entries, each truncated to `<= 160` characters, with zero raw `tool_outputs` blobs.

3. **Budget Bypass on LLM Retries (`_call_llm_with_retry`)**:
   * When an LLM call returns malformed output (raising `ValueError` on parse/validation) or a transient error triggers a retry, `_call_llm_with_retry` currently skips charging `BudgetTracker` for failed attempts.
   * Charge **every** attempt's `tokens_used` and `Decimal` `cost_usd` to `budget.charge(...)` as soon as the LLM response object is returned (before attempting payload validation). If charging would exceed `max_tokens` or `max_usd`, `BudgetTracker.charge` raises `BudgetExceededError` without exceeding limits, and `run()` catches it to return `OrchestratorResult(status="HALTED_BUDGET", ...)`.
