# Briefing: LLM Token Economics, Structured Outputs & Gateway Architecture

Production AI features are distributed systems problems wrapped around probabilistic text generators. Treating an LLM call like a pure function—without token/USD budgets, PII redaction, strict schema validation, or provider circuit breakers—leads to runaway bills, data leaks, silent hallucinations, and p95 latency collapses.

## 1. Stateless Context Windows, Economics & Latency Decomposition

* **Stateless Re-Transmission & Acceptance vs. Comprehension:** LLMs have no server-side memory across turns; every request re-transmits the active context window (~4 characters per token, ~100 tokens ≈ 75 words). An advertised 100k–1M token window is an *acceptance* limit, not a comprehension guarantee—bloated prompts inflate cost, latency, and silent recall degradation.
* **Prefill vs. Decode & SLA Decomposition:** Scope latency SLAs using `End-to-end latency = TTFT + (output_tokens - 1) * TPOT` (for example, `400 ms` TTFT + `199 × 25 ms` TPOT ≈ `5.4 s`). *Prefill* processes prompt tokens in parallel (compute-bound, populating the KV cache) and governs **Time to First Token (TTFT)**; *decode* generates tokens sequentially (memory-bandwidth-bound, streaming weights + KV cache each step) and governs **Time Per Output Token (TPOT)** (`25 ms` ≈ `40 tok/s`, `50 ms` ≈ `20 tok/s`). Streaming collapses user-perceived wait to TTFT.
* **Lost in the Middle (U-Shaped Recall):** Attention recall is strong at the beginning and end of a prompt but drops in the middle. Failures are *silent*—no API error is raised when a buried instruction or retrieved snippet is ignored. Keep prompt ordering deliberate (stable system instructions first, compacted/recent history in the middle, current query last).
* **Exact `Decimal` Accounting:** Commercial models price output tokens far higher than input tokens. Never accumulate per-request micro-cents (`$0.000150` per 1K tokens) using IEEE-754 `float`; use `decimal.Decimal` with explicit quantization (`ROUND_HALF_UP`) so billing totals and per-request caps remain exact.
* **Deterministic Context Trimming & Pre-Flight Scrubbing:** Reserve capacity for the **system prompt** and the **current user query** first, filling remaining budget with history from newest to oldest. Scrub emails, government IDs, `Bearer` tokens, and API keys across **all** prompt segments (`system_prompt`, `history`, and `current_query`) **before** counting tokens, logging, or dispatching upstream calls.

## 2. Token-Level Hallucination & Structured Outputs

LLMs lack a native "abstain" operation. When next-token probabilities are flat (for example, ~12–14% spread across several plausible dates or labels instead of a sharp 95% peak), sampling still emits fluent grammar around guessed *fact tokens*—and because generation is autoregressive, one wrong early token forces every subsequent token to condition on it. Setting `temperature=0` makes flat guesses repeatable, **not** accurate.

Even with explicit formatting instructions, models break naive JSON parsers in production:
1. **Prose & Markdown Wrapping:** Wrapping JSON in ```` ```json ... ``` ```` fences or surrounding it with conversational commentary.
2. **Schema & Type Drift:** Returning invalid enum labels (`"urgent"` instead of `"critical"`), empty lists, wrong types (`"true"` string instead of JSON boolean), or hallucinated extra fields.
3. **Silent Coercion Bugs:** Catching `ValidationError` and substituting default values or using `model_construct()` masks corrupt outputs instead of rejecting or repairing them.

**Defensive Pattern:** Ground facts in context, extract the JSON object span cleanly, validate strictly with **Pydantic v2** (`ConfigDict(extra="forbid")`, `model_validate_json(...)`), and run a **bounded validation repair loop** (`1 + max_retries` total attempts) that feeds `str(exc)` back into the follow-up prompt so the model can self-correct without risking infinite token spend.

## 3. Explicit Gateway Architecture (and When Not to Over-Engineer)

Heavy orchestration frameworks often hide extra LLM calls, opaque retries, and giant system prompts behind abstractions. A clean Python gateway needs only thin, explicit primitives:
* **`Protocol` Provider Ports:** Define narrow interfaces (`complete`, `stream_tokens`) so tests run 100% offline with deterministic fakes instead of monkeypatching HTTP SDKs.
* **Cascading Fallback + Per-Provider Circuit Breaker:** Separate non-retryable caller errors (`400`) from retryable provider faults (`429`/`503`/timeouts). Trip a provider's breaker (`CLOSED -> OPEN -> HALF_OPEN`) on repeated faults so subsequent requests skip the broken provider immediately rather than paying timeout latency on every call.
* **Cancellation-Safe SSE Streaming:** Stream `event: token` and `event: done` frames over `text/event-stream` inside `try ... finally`, closing the upstream provider iterator on early disconnect (`GeneratorExit` or cancellation signal) and never silently switching providers mid-response after tokens have already been emitted.
* **Right-Sizing the Stack:** Centralizing a gateway and router pays off when serving multi-provider traffic, per-tenant USD caps, or mixed difficulty workloads. For a tiny single-provider, low-traffic app, avoid unnecessary extra network hops or complex disaggregated serving pools that add operational failure points without real gain.

## Recommended FDE Reading

* [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
* [Structured model outputs — OpenAI API](https://developers.openai.com/api/docs/guides/structured-outputs)
* [Prefill vs Decode: LLM Inference Optimization](https://outcomeschool.com/blog/prefill-vs-decode-llm-inference-optimization)
