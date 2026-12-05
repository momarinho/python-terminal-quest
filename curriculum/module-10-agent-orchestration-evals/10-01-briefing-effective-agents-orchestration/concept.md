# Building Effective Agents: Workflows, Orchestration & Evals

Agentic AI systems fail in production for boring backend reasons: runaway loops, quadratic token growth, silent retries blowing USD budgets, unapproved side effects, and prompt edits shipped without regression gates.

From a Forward-Deployed Engineering (FDE) perspective, remember a core truth when scoping customer deployments: **the LLM is stateless and executes zero tools**. Production reliability comes from the **harness** (prompts, tool execution, state/memory, error handling, guardrails, observability) and **loop engineering** (budgets, observation trimming, verification, exits). A modest model inside a well-engineered harness consistently beats a frontier model inside an unguarded `while True:` loop.

## 1. Workflows vs. Autonomous Agents (The Predictability/Cost Spectrum)

As emphasized in *Building Effective Agents*, frame **AI Orchestration** vs. **AI Agents** as a predictability-and-cost spectrum before writing a single loop:

* **Workflows (Deterministic AI Orchestration)** coordinate LLMs and tools through **explicit, developer-defined code paths** (sequential pipelines, parallel fan-out, conditional routing, evaluator-optimizer cycles, or state machines such as `PLAN -> ACT -> VERIFY -> DONE`).
* **Agents** let the model dynamically choose its own next tool calls and stopping condition inside a bounded loop.

Default to the **simplest deterministic workflow** that solves the problem. Embed bounded agent loops only where step count and branching cannot be specified upfront—and always enforce hard ceilings on steps, tokens, wall-clock time, and USD.

## 2. Single-Agent Default, Supervisor -> Workers & When *Not* to Go Multi-Agent

Start every customer engagement with a **single agent**. Introduce multi-agent delegation (`Supervisor -> Workers`) only when prompt/tool overload degrades accuracy, subtasks parallelize cleanly, different steps require different model tiers, or security demands isolating untrusted-input readers from privileged tool holders.

Three rules keep multi-agent systems reliable:
1. **Minimal Typed Handoffs:** Pass a compact, schema-validated task DTO (`goal`, `scoped_facts`, `allowed_tools`) instead of forwarding the entire growing conversation transcript. Isolating noisy intermediate tool traces inside worker sub-loops prevents quadratic token growth and stops untrusted text from leaking across boundaries.
2. **Cycle / Ping-Pong Detection:** Cap critic/handoff turns and detect repeated `A -> B -> A -> B` handoffs early to escalate cleanly rather than burning the entire budget.
3. **Architectural Restraint:** If a single model call with typed tools and a grounded RAG index already meets your offline eval thresholds, adding extra agents only adds latency, handoff errors, and cost.

## 3. Risk-Tiered Checkpointing & Human-in-the-Loop (HITL)

Gate every tool by reversibility and blast radius (**Low**: read/search -> auto; **Medium**: draft/minor state -> auto + audit log; **High**: issuing refunds, external comms, rotating credentials, deleting tenant records -> HITL pause):

* Persist a durable **checkpoint snapshot** immediately before the high-impact step and yield/exit the worker cleanly (never block a worker thread with `input()`).
* Pause execution in a `WAITING_APPROVAL` state displaying exact action details (`action_id`, tool, arguments) to prevent **approval fatigue** until a human approves or rejects.
* Make resume **idempotent**: place side-effecting tool calls strictly *after* the interrupt boundary so duplicate approval callbacks return the completed outcome without double-executing mutations.

## 4. Measurable Definition of Done (DoD) & Offline CI Evals

Public benchmarks suffer from saturation and a **real-world gap**. Scope customer acceptance criteria on domain golden datasets across **Task Success Rate**, **Tool Call Accuracy**, **Steps/Cost/Latency per task**, **Error Recovery Rate**, and **Safety/HITL compliance**—measured over 3–5 runs (average and worst-case) due to provider non-determinism even at `temperature=0`.

Prompts, retrieval indices, and routing logic are production code. An offline CI eval harness scores deterministic datasets on retrieval (`Recall@K`, `MRR@K`), answer `groundedness`, `tool_accuracy`, `p95` latency, and total `USD` cost—failing the build before regressions reach users.

## 5. Deterministic Harness Hooks & FDE Field-Delivery Methodology

Shipping reliable AI systems to enterprise clients requires combining **deterministic agent harnesses** with **Forward-Deployed Engineering (FDE)** delivery discipline:
- **Granular Tool Permissions & Guard Hooks (`PreToolUse` / `PostToolUse`):** Scope every agent/worker to the minimum permitted tools, run `PreToolUse` deterministic hooks to enforce path/tenant/budget policies before side effects execute, and run `PostToolUse` hooks to redact PII, wrap untrusted outputs, and log structured traces.
- **On-Demand Isolated Skills & Read-Only Verification:** Use progressive context disclosure—load specialized skills only when invoked rather than stuffing every domain rule into one global prompt—and pair mutating workers with an independent **read-only verification loop** (`ruff`, `pytest`, CI eval gates) before marking work complete.
- **Qualify Requirements & Measure a Baseline First:** Before wiring an LLM or multi-agent graph, clarify ambiguous client goals and measure the existing deterministic/human baseline (median resolution time, accuracy, error rate, cost). Know **when NOT to use agents**: if deterministic SQL or a simple workflow clears the SLA, skip agent loops entirely.
- **Shadow Mode & Wave-1 Rollout with Objective Rollback Gates:** Validate new harnesses in shadow mode against live traffic or golden datasets, then launch a narrow Wave-1 slice governed by pre-agreed numeric rollback gates (`Recall@K`, `groundedness`, `p95` latency, `USD` cap, and deterministic/human fallback).

## Recommended FDE Reading

* [Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [What is Harness Engineering?](https://outcomeschool.com/blog/harness-engineering-in-ai)
