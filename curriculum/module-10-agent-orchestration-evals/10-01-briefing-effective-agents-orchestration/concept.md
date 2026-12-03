# Building Effective Agents: Workflows, Orchestration & Evals

Agentic AI systems fail in production for boring backend reasons: runaway loops, quadratic token growth, silent retries blowing USD budgets, unapproved side effects, and prompt edits shipped without regression gates.

## 1. Workflows vs. Autonomous Agents

As emphasized in *Building Effective Agents*, distinguish two architectures before writing a single loop:

* **Workflows** orchestrate LLMs and tools through **explicit, deterministic code paths** (state machines such as `PLAN -> ACT -> VERIFY -> DONE`, routing classifiers, evaluator-optimizer cycles).
* **Agents** let the model dynamically choose its own next tool calls and stopping condition inside a bounded loop.

Default to the **simplest deterministic workflow** that solves the problem. Add autonomy only where step count and branching cannot be fixed ahead of time—and always enforce hard ceilings on steps, tokens, and USD.

## 2. Supervisor -> Workers & When *Not* to Go Multi-Agent

Multi-agent systems split responsibilities between a **Supervisor** (which routes work and enforces budgets/cycle limits) and specialized **Workers** (which hold narrow tool allowlists).

Two rules keep multi-agent systems sane:
1. **Minimal Typed Handoffs:** Pass a compact, schema-validated task DTO (`goal`, `scoped_facts`, `allowed_tools`) instead of forwarding the entire growing conversation transcript. Unbounded transcript forwarding causes context explosion and leaks untrusted text across boundaries.
2. **Cycle / Ping-Pong Detection:** Detect repeated `A -> B -> A -> B` handoffs early and escalate cleanly rather than burning the entire budget.
3. **Restraint:** If a single model call with typed tools and a grounded RAG index already meets your offline eval thresholds, adding extra agents only adds latency, handoff errors, and cost.

## 3. Checkpointing & Human-in-the-Loop (HITL)

Read-only lookups can run autonomously; **high-impact mutations** (issuing refunds, rotating credentials, deleting tenant records) require governance:

* Persist a durable **checkpoint snapshot** immediately before the high-impact step.
* Pause execution in a `WAITING_APPROVAL` state until a human approves or rejects the specific `action_id`.
* Make resume **idempotent**: duplicate approval callbacks must return the completed outcome without re-running the side effect.

## 4. Offline CI Evals as Release Gates

Prompts, retrieval indices, and routing logic are production code. An offline CI eval harness scores deterministic golden datasets on retrieval (`Recall@K`, `MRR@K`), answer `groundedness`, `tool_accuracy`, `p95` latency, and total `USD` cost—failing the build before regressions reach users.
