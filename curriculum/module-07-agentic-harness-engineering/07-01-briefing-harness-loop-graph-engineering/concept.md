# Harness, Loop & Graph Engineering Under the Hood

Modern coding and enterprise agents—such as **Claude Code**, **Cursor**, **LangChain**, and **LangGraph**—succeed or fail based on the deterministic runtime wrapped around the LLM, not the prompt alone. We divide that runtime into three distinct engineering layers.

## 1. Harness Engineering (The Environment & Governance Boundary)

A **harness** is the deterministic software layer between the model and the outside world (filesystem, shell, APIs, and skills). In tools like Claude Code and Cursor, the harness enforces:

- **Path & Command Permission Policies:** Every file read/write must resolve canonical paths (`Path.resolve()`) against allowed roots and blocked prefixes (preventing `../` traversal or reading `.env`/secrets). Every shell command must pass allowlist/denylist rules and metacharacter checks.
- **Canonicalization Before Policy:** If an agent invokes a tool via an alias (e.g., `sh` -> `bash`), the harness **must** resolve the canonical tool name *before* running permission checks or hooks—otherwise aliases become trivial bypasses.
- **`PreToolUse` and `PostToolUse` Hooks:** Ordered, deterministic Python callbacks around tool execution. `PreToolUse` hooks can `allow`, `deny`, or `rewrite` arguments before any side effect occurs. `PostToolUse` hooks inspect, redact, or annotate tool outputs before they re-enter the model's context.
- **Progressive Skill Disclosure:** Loading every workflow guide into the root system prompt bloats context and causes attention dilution. Instead, a skill registry exposes **Level 1** metadata (`name`, `description`, `triggers`) upfront, loads **Level 2** full `instructions` only when a skill matches, and loads **Level 3** auxiliary `scripts` or resources only when explicitly requested.

## 2. Loop Engineering (Bounded Execution & Economics)

An agent loop repeatedly asks a model/planner for the next action, runs tools through the harness, and feeds observations back. Production **Loop Engineering** guarantees the loop always terminates cleanly:

- **Shared Step, Token & USD Budgets:** One shared budget object tracks `steps`, `tokens`, and `Decimal` USD spend across all model calls, tool retries, and sub-steps. Checks happen *before* execution so a step never overshoots the ceiling silently.
- **Cycle & Repeat-Tool Detection:** A cheap read-only loop (`read_file` -> `run_tests` -> `read_file` -> `run_tests`) can spin for dozens of steps without hitting a USD cap. Canonicalizing `(tool_name, args)` signatures detects both consecutive repeats and alternating ping-pong cycles.
- **Clean Graceful Termination:** When a budget or cycle limit triggers, the loop stops cleanly and returns a structured result with a clear `termination_reason`, partial trace, and spend summary—never an unhandled crash.

## 3. Graph Engineering (Explicit State & Verification Loops)

While a free-form loop lets the model improvise control flow on every turn, **Graph Engineering** (as in **LangGraph**) models multi-step workflows as an explicit, deterministic state machine—such as `PLAN -> ACT -> VERIFY -> RETRY/DONE`:

- **Explicit Edge Guards:** Transitions between nodes are governed by deterministic guard functions over typed state, not hope.
- **State Snapshots:** Recording a deep-copied snapshot at each node transition makes execution auditable and replayable.
- **Independent Verifier Node:** Rather than letting the `ACT` node grade its own work, a dedicated `VERIFY` node evaluates an **isolated snapshot** of the state. Because the verifier receives a copy rather than live shared state, a failed check cannot accidentally corrupt artifacts before `RETRY` runs.
