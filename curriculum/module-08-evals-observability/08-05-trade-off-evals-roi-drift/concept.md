# Trade-Off Quiz: Proving ROI, Shadow Mode & Diagnosing Drift

Technical excellence in evals and observability only drives enterprise adoption when translated into **client ROI**, **safe rollout criteria**, and **fast root-cause diagnosis**. Forward Deployed Engineers (FDEs) bridge the gap between offline metrics and production go-live decisions.

## 1. Baselines Before Coding

Before writing custom prompts, RAG pipelines, or agent loops, FDEs capture a **quantitative baseline** on 20–50 real customer tasks:

* **Current-State Cost & Latency:** Measure how long human operators (or the legacy script) take, error/escalation rates, and current unit cost per ticket.
* **Zero-Code / Simple Baseline:** Benchmark a simple, single-call prompt or keyword search on the golden suite first. Without a baseline, you cannot prove to an enterprise buyer whether a complex multi-step agent actually improved accuracy or merely added latency and USD spend.

## 2. Shadow-Mode Go-Live Criteria

When replacing or augmenting a live workflow, **shadow mode** runs the new AI pipeline in parallel on real production traffic *without* exposing its outputs to end users:

* **What Shadow Mode Validates:** Real input distributions (Data Drift vs. offline golden sets), `p95` latency under production concurrency, actual `Decimal` USD burn per request, tool-call failure rates, and agreement/quality against the incumbent system.
* **Go-Live Gate:** Promotion from shadow mode to canary/production requires meeting pre-agreed **Definition of Done (DoD)** thresholds—e.g., `pass^k` / accuracy >= target, zero ungrounded citations, `p95` latency within SLA, and projected monthly USD cost within the ROI budget.

## 3. Diagnosing Production Degradation: Data Drift vs. Concept Drift vs. Model Regression

When production KPIs dip, FDEs isolate the cause before touching prompts:

1. **Input/Data Drift (High PSI, Stable Golden Suite):** User queries shifted to a new topic or document archetype (e.g., a seasonal product launch), while the frozen offline golden suite still passes. **Action:** Expand the golden suite and ingestion corpus to cover the new distribution.
2. **Concept Drift (Low PSI, Policy/Ground-Truth Changed):** Input distributions look normal, but business rules or expected answers changed. **Action:** Update golden labels, knowledge-base rules, and system prompts.
3. **Model / Harness Regression (Low PSI, Golden Suite Fails):** A pinned model alias silently changed upstream, or a recent prompt/tool edit broke existing behavior. **Action:** Roll back the harness change or pin an immutable model snapshot, then block future merges with CI regression gates.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
* [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)
