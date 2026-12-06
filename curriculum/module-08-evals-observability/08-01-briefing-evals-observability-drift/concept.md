# Briefing: Evals, Observability & Drift in Production AI

Shipping an LLM feature without automated evaluations and structured telemetry turns your enterprise users into unwitting QA testers. In production, model outputs are probabilistic, retrieval corpora mutate, and upstream user behavior shifts—meaning "it worked on my laptop" is not an engineering standard.

## 1. The Evaluation Pyramid & Public Benchmark Traps

Public leaderboards suffer from **benchmark saturation** and **training-data contamination**: a high score on a generic reasoning test rarely predicts whether an agent will respect a customer's RBAC schema or handle messy PDF tables. Forward Deployed Engineers (FDEs) anchor delivery on a **domain-specific golden suite** (starting with 20–50 real, failure-prone customer tasks) evaluated across three tiers:

1. **Code-Based (Deterministic) Graders:** Fast, zero-cost CI checks for schema validity, `Recall@K`, `MRR@K`, citation existence, tool selection, ordered tool trajectories, `p95` latency, and `Decimal` USD cost.
2. **Model-Based Graders (LLM-as-a-Judge):** Nuanced scoring for open-ended prose, tone, and completeness where regexes fall short.
3. **Human Trace Audits:** Weekly inspection of raw transcripts and edge cases to calibrate automated judges and catch silent failure modes.

Separate **Capability Evals** (hard tasks where you want to climb from a low baseline, measured by **`pass@k`**: probability at least 1 of $k$ trials succeeds) from **Regression Evals** (must-pass CI gates near 100%, measured by **`pass^k`**: probability all $k$ trials succeed consistently).

## 2. LLM-as-a-Judge Biases & Calibration

Using an LLM to grade another LLM introduces systematic biases unless explicitly mitigated:

* **Position Bias:** Judges often favor whichever response appears first (or last) in a pairwise prompt. **Mitigation:** Run **pairwise swapping**—evaluate `(A, B)` and `(B, A)`, and only declare a winner when both orderings agree (otherwise return `TIE`).
* **Verbosity Bias:** Judges tend to reward longer, more padded answers over concise, accurate ones. **Mitigation:** Use explicit, criterion-weighted rubrics that penalize fluff and reward conciseness.
* **Self-Enhancement Bias:** Models often rate outputs from their own model family higher. **Mitigation:** Use a distinct judge model or calibrate judge scores against a **human-labeled golden set** (tracking Mean Absolute Error, systematic leniency/harshness bias, and exact agreement rate).

## 3. RAG Evals vs. Agent Trajectory Evals

* **RAG Evals:** Retrieval bounds generation—if the right chunk never enters the top-$k$ context, the generator will hallucinate or hedge. Measure **`Recall@K`** (coverage of expected documents in top $k$), **`MRR@K`** (how high the first relevant document ranks), and **citation faithfulness / groundedness** (fail closed to `0.0` if citations are empty or reference unretrieved doc IDs).
* **Agent Evals:** An agent can reach the right final answer via a broken or wasteful path. Measure **tool selection accuracy**, **ordered trajectory match**, **step efficiency** (`optimal_steps / actual_steps`), and **goal completion** alongside **`pass@k`** vs **`pass^k`**.

## 4. Observability: Traces, Spans & Metrics

Evaluation tells you *how good* a run was; **observability** tells you *what happened* inside it. Following OpenTelemetry GenAI semantic conventions, structure telemetry as **`Session -> Trace -> nested Spans`**:

* Propagate `trace_id` and `parent_span_id` across async/sync boundaries using Python `contextvars.ContextVar` so nested retrieval, LLM, and tool spans correlate automatically—and always reset context tokens in `finally` blocks.
* Record `duration_ms`, `prompt_tokens`, `completion_tokens`, exact `Decimal` `cost_usd`, `status` (`OK` / `ERROR`), and `error_type` on every span (including failed/retried calls so retry cost leaks never hide).

## 5. Data Drift vs. Concept Drift

Even a frozen model weight and frozen prompt will degrade over time:

* **Data Drift (Input Shift):** The distribution of incoming queries or retrieved documents changes (e.g., new product lines, longer queries, shifted embedding/score distributions), detectable via **Population Stability Index (PSI)** before accuracy collapses.
* **Concept Drift (Mapping Shift):** The relationship between input and expected output changes (e.g., a new compliance rule makes yesterday's "correct" answer wrong, or a silent upstream model update alters tool-calling behavior), detectable via **golden-set pass-rate drops** and human trace audits.

## Recommended FDE Reading

* [Demystifying evals for AI agents — Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
* [Semantic Conventions for GenAI Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md)
* [How to Evaluate AI Agents? Metrics, Methods, and Best Practices](https://outcomeschool.com/blog/ai-agent-evaluation)
* [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)
