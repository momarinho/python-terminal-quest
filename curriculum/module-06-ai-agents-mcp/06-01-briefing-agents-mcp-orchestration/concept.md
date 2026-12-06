# Briefing: AI Agents, Tool Use, MCP & Multi-Agent Orchestration

Production AI systems fail for boring backend reasons: unvalidated tool arguments, runaway `while True:` loops, quadratic context bloat, Confused Deputy tenant leaks, and unapproved destructive actions. As a Forward-Deployed Engineer (FDE), anchor every design around one rule: **the LLM is stateless and executes zero tools—the model asks, and deterministic host code decides.**

## 1. Function Calling & Constrained Decoding

- **Function Calling Loop**: A multi-turn state machine (`user` -> model emits structured tool intent `name` + JSON `arguments` -> host validates schema, binds caller identity, checks policy, and executes -> trimmed `tool` result appended -> model resumes).
- **Constrained Decoding**: Precomputes valid next-token masks per state from a JSON Schema, regex, or context-free grammar (CFG) and sets disallowed token logits to `-inf` at decode time.
- **Critical Limit**: Constrained decoding guarantees **syntax and shape**, never **semantic truth or security**. Valid JSON can still carry a hallucinated ID, an SSRF URL, or an unauthorized `tenant_id`. Always validate semantics, bounds, and authorization in deterministic Python code.

## 2. ReAct vs. Plan-and-Execute vs. Reflection & Agent Memory

Choose the simplest pattern that clears your offline eval bar:

- **Workflows before open-ended agents**: Prefer deterministic code paths (pipelines, routers, state machines like `PLAN -> ACT -> VERIFY -> DONE`) over unconstrained loops.
- **ReAct (Reason + Act)**: Interleaves `Think -> Act -> Observe` on every step. Best for exploratory tasks where step $N+1$ depends on step $N$, but pays a full reasoning call per step.
- **Plan-and-Execute**: Pays once upfront with a strong Planner to emit a structured step plan, executes narrow steps with a cheaper Executor, and invokes a bounded Re-Planner only when a step fails or assumptions break.
- **Reflection (Evaluator-Optimizer)**: Separates a Generator from a Critic/Verifier with independent grounding tools (e.g., `pytest`, schema checks) and a hard retry cap to prevent infinite self-critique.
- **Agent Memory**:
  - *Short-term / Working Memory*: Active goal, plan, and recent observations—kept bounded via **observation trimming** (head/tail, top-K) and **turn compaction** to prevent forgetting/expensive loops.
  - *Long-term / Episodic & Semantic Memory*: Persisted facts/preferences across sessions—must be tenant-scoped and integrity-checked against memory poisoning (`ASI06`).

## 3. MCP (Model Context Protocol), Agent Skills & OKF

- **MCP Architecture**: Collapses `M x N` bespoke integrations into `M + N` using **JSON-RPC 2.0** across a **Host** (manages LLM turns, policies, approval UX), **Client** (1:1 session per server), and **Server** (`stdio` for local isolation; `Streamable HTTP` for remote services).
- **Lifecycle & Primitives**: Handshake via `initialize` + `notifications/initialized`, followed by `tools/list`, `tools/call`, `resources/list`, `resources/read`, and `prompts/*`. Standard JSON-RPC error codes (`-32700` parse, `-32600` invalid request, `-32601` method not found, `-32602` invalid params, `-32603` internal error) distinguish protocol errors from tool-level `isError: true` feedback.
- **Agent Skills (`SKILL.md`) & Progressive Disclosure**: While **MCP supplies tool reach**, **Skills supply workflow know-how** in three progressive stages: Level 1 (always-on `name` + `description` YAML frontmatter, ~100 tokens), Level 2 (`SKILL.md` instructions loaded on match), Level 3 (auxiliary scripts/docs loaded only when needed).
- **OKF (Output Knowledge Formatting)**: Emitting structured, schema-bound knowledge artifacts (typed summaries, citations, and action records) at step boundaries so downstream orchestrators and audit logs consume deterministic data instead of raw prose.

## 4. Multi-Agent / SubAgents, Computer-Use, Browser & Deep Research Agents

- **Single-Agent Default**: Start with one agent. Add **Supervisor -> SubAgents** delegation only when tool/prompt overload hurts accuracy, subtasks parallelize cleanly, steps need different model tiers, or security requires isolating untrusted-input readers from privileged tool holders.
- **Multi-Agent Guardrails**: Pass minimal **typed DTO handoffs** (never dump full conversation transcripts), isolate noisy tool traces inside sub-loops, enforce **ping-pong/cycle detection** (`A -> B -> A -> B`), and gate high-impact writes with **durable HITL checkpoints** (pause cleanly, resume idempotently after approval).
- **Computer-Use, Browser & Deep Research Agents**:
  - *Computer-Use & Browser Agents* operate over screenshots/accessibility trees or DOM actions (`click`, `type`, `navigate`) inside sandboxed environments—high blast radius requires strict domain allowlists, credential isolation, and HITL before form submissions or purchases.
  - *Deep Research Agents* fan out parallel search/read subagents with strict step/source/USD budgets, observation compression, and **Indirect Prompt Injection** defenses (`<untrusted_data>` spotlighting + privilege separation) because web pages and documents are untrusted data.

## Recommended FDE Reading

- [MCP Architecture Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/architecture)
- [Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
- [What are Agent Skills?](https://outcomeschool.com/blog/what-are-agent-skills)
- [How does Constrained Decoding work?](https://outcomeschool.com/blog/constrained-decoding)
