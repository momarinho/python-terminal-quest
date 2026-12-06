# Function Calling, Constrained Decoding & ReAct / Plan-and-Execute Memory

In production, **the model asks and the host decides**. Even when an LLM uses constrained decoding to emit valid JSON, syntax guarantees shape—not authorization, semantic safety, or loop termination.

## 1. Constrained Decoding vs. Semantic Validation

`ConstrainedOutputValidator.validate_json(raw_text, schema_model, blocked_patterns=())`:
- Parses `raw_text` as JSON and validates it against `schema_model` (which must use `ConfigDict(extra="forbid")`).
- Checks all string fields (recursively) against `blocked_patterns` (e.g., `"http://169.254.169.254"`, `"<script>"`) to prove that **valid JSON shape != semantic safety**.
- Raises `ConstrainedDecodeError` on malformed JSON, schema violations, or blocked pattern matches.

## 2. Strict Function Calling Registry (`StrictToolRegistry`)

- `CallerContext(tenant_id, actor_id, allow_side_effects=False, approved_tools=frozenset())`:
  - Raises `ToolPolicyError` if `tenant_id` is blank.
  - Rejects `"tenant_id"` or `"actor_id"` inside `raw_args` (`ToolPolicyError`) to prevent Confused Deputy overrides.
  - Enforces `ConfigDict(extra="forbid")` on every `ToolSpec.args_model` at registration (`ValueError`), raising `ToolValidationError` on invalid arguments and `UnknownToolError` on unknown tool names.
  - Blocks `side_effect=True` tools when `ctx.allow_side_effects` is `False`, and blocks `requires_approval=True` tools when `spec.name` is not in `ctx.approved_tools` (`ToolPolicyError`).
  - `list_tools(read_only=False)` hides `side_effect=True` tools when `read_only=True`.

## 3. Bounded Agent Memory (`AgentMemory`)

- `record_observation(step, tool_name, text)`: trims `text` to `max_obs_chars` (appending `"...[truncated]"` when exceeded), appends `(step, tool_name, trimmed)`, and when `len(observations) > max_entries`, compacts the oldest entry into `compacted_summary` so working memory never grows unboundedly.
- `remember_fact(tenant_id, key, value)` and `recall_facts(tenant_id)`: stores tenant-scoped episodic facts so tenants never read each other's memory.

## 4. ReAct & Plan-and-Execute Runner (`AgentLoopRunner`)

- `GlobalBudget(max_steps, max_tokens, max_usd)`: tracks usage via `BudgetLedger` with exact `Decimal` USD math. Exceeding any ceiling halts with `"STEP_BUDGET_EXCEEDED"`, `"TOKEN_BUDGET_EXCEEDED"`, or `"USD_BUDGET_EXCEEDED"`.
- **ReAct mode (`run_react`)**: Loops `Think -> Act -> Observe`, recording trimmed observations in `AgentMemory`. Detects repeated identical `(tool_name, args)` calls (`DUPLICATE_TOOL_CALL` -> halts with `"REPEATING_LOOP"` on the second consecutive duplicate).
- **Plan-and-Execute mode (`run_plan_execute`)**: Calls `planner.create_plan(goal)` once, executes each `PlanStep` via `StrictToolRegistry`, and on tool error invokes `planner.replan(goal, failed_step, error)` up to `max_replans` times—halting with `"REPLAN_EXHAUSTED"` if `max_replans` is exceeded or if the new plan is identical to the previous plan.

## Recommended FDE Reading

- [How does Function Calling work in LLMs?](https://outcomeschool.com/blog/how-does-function-calling-work-in-llms)
- [How does Constrained Decoding work?](https://outcomeschool.com/blog/constrained-decoding)
- [What is a Plan-and-Execute Agent and How Does It Work?](https://outcomeschool.com/blog/plan-and-execute-agent)
