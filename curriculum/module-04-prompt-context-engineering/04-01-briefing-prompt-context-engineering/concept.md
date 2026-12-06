# Briefing: Prompt & Context Engineering, Compaction & Caching

Prompt engineering is about **how you phrase instructions**; **context engineering** is about **what tokens occupy the model's finite working memory at every step**—and in what order. In production AI systems, careless prompt layout causes silent accuracy drops, runaway retry bills, and 0% prefix cache hit rates.

---

## 1. Core Prompting Patterns

| Technique | Mechanism | Best Used For | Key Production Trade-off |
| --- | --- | --- | --- |
| **System Prompt** | High-priority role, policy, and output contract at the top of the message list | Anchoring persona, safety boundaries, and schema rules | Must stay stable across requests to preserve prefix caching |
| **In-Context Learning (ICL)** | Zero-shot or few-shot `(input, output)` demonstrations inside the prompt | Calibrating edge-case formatting, tone, and classification boundaries | Consumes prefix tokens; examples should be curated and fixed in order |
| **Chain-of-Thought (CoT)** | Instructing the model to reason step by step before emitting the final answer | Multi-step arithmetic, policy triage, and root-cause analysis | Increases output tokens and latency; still vulnerable to single-path errors |
| **Self-Consistency** | Sampling `k` diverse CoT paths (`temperature > 0`) and taking a majority vote | High-stakes reasoning where a single CoT sample has variance | Multiplies inference cost and latency by `k`; bound `k` explicitly |
| **Prompt Chaining** | Decomposing a complex task into sequential stages with programmatic gates between them | Deterministic workflows (`extract -> validate -> transform -> summarize`) | Higher orchestration complexity, but far easier to test and bound |
| **Tree of Thoughts (ToT)** | Generating, scoring, and pruning multiple candidate reasoning branches with backtracking | Open-ended planning, puzzle/code search, and multi-constraint synthesis | High token/compute cost; requires explicit depth and beam-width caps |

---

## 2. Context Engineering & Deterministic Compaction

Context windows are **not free infinite RAM**. As conversation history grows:
1. **Attention dilution ("lost in the middle")** degrades instruction following.
2. **Input token cost and time-to-first-token (TTFT)** scale with prompt length.
3. **Hard token limits** cause abrupt truncation if unmanaged.

**Deterministic Context Compaction** solves this without losing critical state:
- **Pin invariants**: Always retain the `system_prompt` and explicit `pinned_facts` (e.g., `tier=enterprise`, `locale=en-US`).
- **Keep recent turns verbatim**: Preserve the most recent `N` turns so immediate conversational context stays sharp.
- **Summarize stale history**: Collapse older turns beyond the recent window into a bounded `[COMPACTED_HISTORY]` summary block so total tokens stay strictly under `max_tokens`.

---

## 3. Prompt Caching (Prefix KV-Cache Optimization)

Modern LLM providers cache the **exact leading token prefix** (KV cache) across requests, discounting cached input tokens by 50–90% and cutting TTFT.

A prefix cache hit requires **byte-for-byte / token-for-token prefix stability**:
- **Put static content first**: System prompt, canonicalized (sorted) tool schemas, and fixed few-shot examples.
- **Put volatile content last**: Current timestamp, `request_id`, per-user PII/session state, retrieved RAG chunks, and the latest user turn belong at the **tail** of the prompt.
- **Never** interpolate `datetime.now()`, random UUIDs, or shuffled dict keys at the top of the system prompt—one changed token at index 5 invalidates the remaining thousands of prefix tokens.
