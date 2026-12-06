# Bug Hunt: Runaway Coding-Agent Harness

An autonomous coding agent ran away in staging last night. Inspect `incident.log` and `agent_harness.py` to locate and fix **three production defects** without breaking existing happy-path behavior:

1. **`PreToolUse` Hook Bypass on Aliased Tool Calls:**
   - Security hooks registered for canonical tool names (such as `"bash"`) are being skipped when the agent invokes an alias (such as `"sh"` or `"shell_exec"`).
   - **Invariant:** `AgentHarness.call_tool(tool_name, args)` must resolve `self.aliases` to the canonical tool name **before** running `pre_hooks` and before recording the canonical tool name in `audit_log`.

2. **Infinite Retry Loop Ignoring Budget & `max_retries`:**
   - In `AgentHarness.run_workflow(...)`, when `verify_fn` returns `passed=False`, the `RETRY` branch loops back to `ACT` without enforcing `max_retries` or `budget.can_afford(steps=1, usd=step_usd)` / `budget.charge(...)`.
   - **Invariant:** Every `ACT` attempt must check and charge `budget` (`steps=1, usd=step_usd`) before executing, and retries must stop cleanly when `retries_used >= max_retries` or when `budget` is exhausted (`status="BUDGET_EXHAUSTED"` or `"MAX_RETRIES_EXCEEDED"`).

3. **Verifier Mutating Shared State:**
   - `verify_fn` is passed the live `state` dictionary directly, allowing diagnostic mutations inside `verify_fn` to corrupt `state` before `RETRY` or final return.
   - **Invariant:** `verify_fn` must receive `copy.deepcopy(state)` so any in-place edits inside `verify_fn` are isolated and discarded.
