# Boss Fight: Deterministic Agent Harness, Graph Runtime & Verifier Engine

Combine all three layers of Module 7 into a single deterministic `AgentHarnessRuntime` in `harness_runtime.py`.

## Architecture & Contracts

### 1. Harness Layer
- `HarnessPolicyError(Exception)` and `HookDecision(action, reason="", rewritten_args=None)`.
- `PathPolicy(allowed_roots, denied_patterns=(".env", ".git", "id_rsa"))` with `validate(raw_path) -> Path`.
- `CommandPolicy(allowed_commands, denied_tokens=...)` with `validate(command) -> list[str]`.
- `SkillCatalog`: 3-level progressive disclosure (`list_catalog()` Level 1, `load_skill(name)` Level 2, `load_script(skill_name, script_name)` Level 3).
- `AgentHarnessRuntime.execute_tool(tool_name, args) -> dict[str, Any]`:
  1. Canonicalize `tool_name` via `resolve_tool_name` **before** hooks or policies.
  2. Run `PreToolUse` hooks (`deny` -> audit `"denied"` + raise `HarnessPolicyError`; `rewrite` -> update args).
  3. Enforce `PathPolicy` / `CommandPolicy` if configured on the registered tool.
  4. Execute tool handler, run `PostToolUse` hooks, append `"ok"` to `audit_log`, return `{"tool": canonical, "output": output}`.

### 2. Loop Layer
- `RuntimeTerminationReason(StrEnum)`: `DONE`, `BUDGET_EXHAUSTED`, `MAX_STEPS_EXCEEDED`, `CYCLE_DETECTED`, `EDGE_GUARD_BLOCKED`, `VERIFICATION_FAILED`, `POLICY_DENIED`.
- `RuntimeBudget(max_steps, max_tokens, max_usd)` with `can_afford(...)` and `charge(...)`.
- `CycleDetector(max_consecutive_repeats=2)` with `record_and_check(canonical_tool, args) -> bool` (detecting both consecutive repeats and `A -> B -> A -> B` ping-pong cycles).

### 3. Graph & Isolated Verifier Layer
- `AgentHarnessRuntime.run_graph(*, initial_state, plan_fn, act_fn, verify_fn, budget, cycle_detector=None, edge_guards=None, max_retries=2) -> RuntimeResult`:
  - Runs `PLAN -> ACT -> VERIFY -> (DONE | RETRY -> ACT | VERIFICATION_FAILED)`.
  - `act_fn(state_copy, tool_executor)` calls `tool_executor(ToolCallRequest(tool_name, args, tokens, usd))` which checks `budget.can_afford`, canonicalizes the tool name, checks `cycle_detector`, charges `budget`, and invokes `execute_tool`.
  - If budget, cycle, or policy stops execution inside `ACT`, `run_graph` terminates cleanly with the corresponding `RuntimeTerminationReason` and `state["last_error"]`.
  - `verify_fn(copy.deepcopy(state))` evaluates an isolated copy; its in-place mutations are discarded, and `state["verification"]` is recorded cleanly.
  - Every node transition records a `GraphSnapshot(step_index, node, state_copy, next_node)` and checks `edge_guards.get((src, dst))`.
