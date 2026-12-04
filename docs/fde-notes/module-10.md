# FDE Reference Notes — module-10

## 1. FDE Customer Framing & Definition of Done
- **Workflows before open-ended agents:** Frame **AI Orchestration** (developer-defined control flow: sequential, parallel, conditional, bounded loop) vs. **AI Agents** (LLM-decided runtime flow) as a predictability/cost spectrum. Default to deterministic orchestration and embed bounded agent loops only where steps cannot be specified upfront.
- **Harness > raw model swap:** Explain to customers that the LLM is stateless and executes zero tools; production reliability comes from the **harness** (prompts, tool execution, state/memory, error handling, guardrails, observability) and **loop engineering** (budgets, observation trimming, verification, exits). A modest model in a well-engineered loop beats a frontier model in an unguarded `while True`.
- **Single-agent default:** Start with one agent; introduce multi-agent delegation only when prompt/tool overload degrades accuracy, subtasks parallelize cleanly, different steps need different models, or security requires isolating untrusted-input readers from privileged tool holders.
- **Measurable Definition of Done (DoD):** Public benchmarks suffer from saturation and a **real-world gap**. Scope customer acceptance criteria on domain test suites across: **Task Success Rate**, **Tool Call Accuracy**, **Steps/Cost/Latency per task**, **Error Recovery Rate**, and **Safety/HITL compliance**—measured over 3–5 runs (average and worst-case) due to provider/floating-point non-determinism even at `temperature=0`.

## 2. Production Mechanisms, Failure Modes & Trade-Offs
- **Engineered Agent Loop & Stop Conditions:** Every turn runs `Think (LLM) -> Act (Harness executes tool) -> Observe (Harness appends trimmed result)`. Pair the **natural stop** (`is_done`) with hard **code safety stops**: `max_steps`, wall-clock timeout, token/USD budget, and human interrupt. Never trust `is_done` on faith—run a deterministic `verify(goal)` check before exiting, feeding verification failures back into context to prevent the **lying loop**.
- **Plan-and-Execute vs. ReAct:**
  - *ReAct* pays for a heavy reasoning call every step (best for exploratory tasks where step $N+1$ depends on step $N$).
  - *Plan-and-Execute* pays once upfront with a strong Planner LLM, executes narrow steps with a cheaper Executor LLM (or bounded sub-agent), and invokes a Re-Planner only on errors or invalidated assumptions.
  - *Failure modes:* **Bad Plan** (mitigate with tool schemas + concrete step specs), **Step Drift** (bind exact tool name, args, and expected output per step), **No Re-Planning**, **Over-Planning**, and **Infinite Re-Planning** (cap re-plan count + halt if plan is unchanged across 2 consecutive re-plans).
- **Multi-Agent Coordination & Isolation:** Three communication modes—structured **Message Passing**, **Shared State / Blackboard**, and **Handoffs** (`Message + Control transfer`)—over five topologies (Sequential, Parallel, Router, Hierarchical, Graph). Enforce typed JSON DTOs rather than free-text chat; give Critics independent grounding tools; cap critic/handoff loops to stop non-converging chatter; isolate noisy intermediate tool traces inside **sub-loops** so the parent context stays compact.
- **Loop Failure Matrix:**
  - *Endless loop* -> hard step/cost budgets + machine-checkable finish line.
  - *Repeating loop* -> detect duplicate `(tool, args)` calls, block execution, and inject actionable error hints (`"Already failed twice; try X"`).
  - *Forgetting / Expensive loop* -> trim observations (head/tail lines, top-K results) before appending; compact older turns into summaries instead of dropping state.
  - *Drifting loop* -> pin the original goal and active plan at the top of context every turn.
- **HITL & Durable Checkpointing:** Gate actions by reversibility and blast radius (**Low**: read/search -> auto; **Medium**: draft/minor state -> auto + audit log; **High**: payments, external comms, deletes -> HITL pause). Never block a worker thread with `input()`; persist full state as a **checkpoint** in durable storage, emit exact action details (tool, args, rationale) to avoid **approval fatigue**, and terminate the process. On resume, place side-effecting tool calls strictly *after* the `interrupt` boundary so step replay does not duplicate actions; pass human rejection reasons back to the agent so it replans, and enforce approval timeouts with safe defaults.
- **Observability & Agent Evaluation:**
  - *Observability ("what happened"):* `Session -> Trace -> nested Spans` (via OpenTelemetry GenAI conventions) capturing prompts, responses, model, temperature, tokens, USD cost, tool inputs/outputs, retries, and errors—with PII/secret masking before storage.
  - *Evaluation ("how good it was"):* Score **Outcome** (Task Success), **Trajectory** (Exact, In-Order, Any-Order, Step Precision/Recall), **Tool Use** (selection, args, execution success, zero hallucinated tools), and **Planning** (completeness, order, feasibility, efficiency). Combine deterministic automated assertions in CI, human-validated **LLM-as-a-Judge** for open-ended quality, and weekly human trace audits in sandboxed regression suites.

## 3. Stage-by-Stage Enrichment Map
- **`10-01` (Briefing):** Contrast deterministic AI Orchestration vs. dynamic Agent loops; teach the single-agent-first rule, harness-vs-model leverage, and typed handoff/HITL architectural trade-offs.
- **`10-02` (State Machine & Global Budgets):** Map `PLAN -> ACT -> VERIFY -> DONE` directly to engineered loop invariants—mandatory code-level verification before `DONE`, explicit transition guards, and hard step/token/USD ceilings as non-bypassable safety stops.
- **`10-03` (Supervisor -> Workers & Ping-Pong Detection):** Apply structured DTO handoffs (`Message + Control transfer`), sub-loop context isolation (preventing transcript/token bloat in the supervisor), and bounded turn/cycle detection against `A <-> B` ping-pong and non-converging critic loops.
- **`10-04` (Checkpoint HITL Pause/Resume):** Implement risk-tiered tool gating (read-only auto vs. irreversible high-impact pause), durable checkpoint persistence across process restarts, idempotent post-interrupt side effects, timeout defaults, and structured rejection feedback.
- **`10-05` (Offline CI Evals Harness):** Operationalize multi-axis agent evaluation—combining retrieval/groundedness metrics with tool-selection accuracy, trajectory/outcome assertions, p95 latency, and USD cost regression gates in a deterministic sandbox.
- **`10-06` (Bug Hunt — Runaway Orchestrator):** Diagnose classic production loop failures in `incident.log`: duplicate `(tool, args)` repeating loops, untrimmed/unisolated worker transcript bloat (expensive/forgetting loop), and retry paths bypassing global token/cost accounting.
- **`10-07` (Boss — Governed Triage Orchestrator):** Synthesize the full production harness: least-privilege tool separation, bounded Supervisor -> Workers DTO orchestration, global budgets, idempotent SQLite HITL checkpoints, OTel-style trace/span observability, and CI eval gates.

## 4. Verified Reading Links
- [What is an AI Agent Loop?](https://outcomeschool.com/blog/ai-agent-loop)
- [What is a Plan-and-Execute Agent and How Does It Work?](https://outcomeschool.com/blog/plan-and-execute-agent)
- [How do Human-in-the-Loop agents work?](https://outcomeschool.com/blog/human-in-the-loop-agents)
- [What are Multi-Agent Systems and When Should We Use Them?](https://outcomeschool.com/blog/multi-agent-systems)
- [What is AI Orchestration? How It Works and the Common Patterns](https://outcomeschool.com/blog/ai-orchestration)
- [What is Harness Engineering?](https://outcomeschool.com/blog/harness-engineering-in-ai)
- [What is Loop Engineering?](https://outcomeschool.com/blog/what-is-loop-engineering)
- [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
- [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)

## Primary Official Sources (Verified)

- **[Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)** (HTTP 200; redirected 308 from `https://www.anthropic.com/engineering/building-effective-agents`)
  - Defines **Workflows** (LLMs/tools orchestrated through predefined code paths) vs. **Agents** (LLMs dynamically directing their own tool calls and control flow), advocating simplicity first before adding framework or agentic overhead.
  - Catalogs core patterns—**Augmented LLM**, **Prompt Chaining**, **Routing**, **Parallelization**, **Orchestrator-Workers**, and **Evaluator-Optimizer**—plus **Agent-Computer Interface (ACI)** rigor and sandbox testing before production.
  - *Stage mapping:* `10-01` (workflows-before-agents framing), `10-02` (bounded loop control), `10-03` (Orchestrator-Workers & Evaluator-Optimizer topologies), `10-07` (end-to-end architecture trade-offs).

- **[Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)** (HTTP 200; redirected 308 from `https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents`)
  - Standardizes agent evaluation terms (**Task**, **Trial**, **Transcript**, **Outcome**, **Grader**, **Harness**) and three grader classes: **Code-based** (fast/objective), **Model-based** (nuanced, requires human calibration), and **Human** (gold standard).
  - Separates **Capability evals** (low initial pass rate to climb) from **Regression evals** (~100% CI gates), introduces **`pass@k`** (at least one success) vs. **`pass^k`** (consistent success across all $k$ trials), and recommends starting with 20–50 real tasks while inspecting raw transcripts.
  - *Stage mapping:* `10-01` (DoD scoping), `10-05` (offline CI eval harness, `pass@k`/`pass^k`, capability vs. regression gates), `10-06` (transcript auditing), `10-07` (automated CI regression gating).

- **[How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)** (HTTP 200; redirected 308 from `https://www.anthropic.com/engineering/multi-agent-research-system`)
  - Details a hierarchical **Lead Agent -> parallel Subagents** architecture where subagents isolate noisy exploration in separate context windows and compress findings back to the lead agent; documents ~4x single-agent and ~15x multi-agent token multipliers vs. chat.
  - Highlights production guardrails: explicit delegation specs and effort-scaling rules to prevent runaway subagent spawning, durable state across long loops, and ~20-query evals paired with human trace review.
  - *Stage mapping:* `10-01` (multi-agent cost justification), `10-03` (subagent context isolation & bounded delegation), `10-04` (durable state across pauses/restarts), `10-06` (diagnosing runaway spawn/token bugs), `10-07` (governed multi-agent triage).

- **[Writing effective tools for agents — with agents — Anthropic](https://www.anthropic.com/research/writing-tools-for-agents)** (HTTP 200; redirected 308 from `https://www.anthropic.com/engineering/writing-tools-for-agents`)
  - Covers high-leverage tool consolidation, clear service/resource namespacing, returning human-readable signal over opaque IDs, token-efficient outputs (pagination, filtering, truncation), and unambiguous parameter schemas refined via agent eval traces.
  - *Stage mapping:* `10-03` (unambiguous worker tool contracts), `10-04` (readable action arguments for HITL review), `10-06` (eliminating context bloat from oversized tool payloads), `10-07` (token-bounded least-privilege tools).

- **OpenTelemetry GenAI Semantic Conventions**
  - [OpenTelemetry GenAI Docs (Moved Notice)](https://opentelemetry.io/docs/specs/semconv/gen-ai/) (HTTP 200 — official pointer noting GenAI conventions moved to the dedicated repository)
  - [open-telemetry/semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai) (HTTP 200 — canonical OpenTelemetry GenAI semantic conventions repository)
  - [Semantic Conventions for GenAI Agent & Framework Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md) (HTTP 200 — defines `create_agent`, `invoke_agent` for LLM-driven flow vs. `invoke_workflow` for code-defined flow, `plan`, `execute_tool`, `gen_ai.operation.name`, `gen_ai.agent.name`, `gen_ai.conversation.id`, and `gen_ai.invoke_agent.exception`)
  - [Semantic Conventions for GenAI Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md) (HTTP 200 — defines inference, embeddings, retrievals, `fetch_response`, memory, tool spans, and opt-in content/streaming capture)
  - *Stage mapping:* `10-02` (`invoke_workflow` vs. `invoke_agent` & `plan` span semantics), `10-03` (nested span correlation via `gen_ai.conversation.id`), `10-06` (exception/retry/token span forensics), `10-07` (OTel-conformant agent observability).
