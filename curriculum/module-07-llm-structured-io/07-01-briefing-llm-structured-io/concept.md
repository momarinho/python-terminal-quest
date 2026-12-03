# Briefing: LLM Token Economics, Structured Outputs & Gateway Architecture

Production AI features are distributed systems problems wrapped around probabilistic text generators. Treating an LLM call like a pure function—without token/USD budgets, PII redaction, strict schema validation, or provider circuit breakers—leads to runaway bills, data leaks, and p95 latency collapses.

## 1. Token & USD Economics + Latency Budgets

* **Input vs. Output Asymmetry:** Commercial models price output tokens higher than input tokens and generate them sequentially, making output length (`max_output_tokens`) and prompt bloat the primary drivers of both USD cost and total latency.
* **Exact `Decimal` Accounting:** Never accumulate per-request LLM micro-cents (`$0.000150` per 1K tokens) using IEEE-754 `float`. Use `decimal.Decimal` with explicit quantization (`ROUND_HALF_UP`) so billing totals and per-request caps remain exact.
* **Deterministic Context Trimming:** Always reserve capacity for the **system prompt** and the **current user query** first. Fill remaining budget with conversation history from newest to oldest, dropping the oldest turns first.
* **Pre-Flight PII & Secret Scrubbing:** Scrub emails, government IDs, `Bearer` tokens, and API keys across **all** prompt segments (`system_prompt`, `history`, and `current_query`) **before** counting tokens, logging, or dispatching upstream calls.

## 2. Production LLM Failure Modes & Structured Outputs

Even top models break naive JSON parsers in production:
1. **Prose & Markdown Wrapping:** Wrapping JSON in ```` ```json ... ``` ```` fences or surrounding it with conversational commentary.
2. **Schema & Type Drift:** Returning invalid enum labels (`"urgent"` instead of `"critical"`), empty lists, wrong types (`"true"` string instead of JSON boolean), or hallucinated extra fields.
3. **Silent Coercion Bugs:** Catching `ValidationError` and substituting default values or using `model_construct()` masks corrupt outputs instead of rejecting or repairing them.

**Defensive Pattern:** Extract the JSON object span cleanly, validate strictly with **Pydantic v2** (`ConfigDict(extra="forbid")`, `model_validate_json(...)`), and run a **bounded validation repair loop** (`1 + max_retries` total attempts) that feeds `str(exc)` back into the follow-up prompt so the model can self-correct without risking infinite loops.

## 3. Gateway Architecture Without Magic Frameworks

Heavy orchestration frameworks often hide extra LLM calls, opaque retries, and giant system prompts behind abstractions. A clean Python gateway needs only thin, explicit primitives:
* **`Protocol` Provider Ports:** Define narrow interfaces (`complete`, `stream_tokens`) so tests run 100% offline with deterministic fakes instead of monkeypatching HTTP SDKs.
* **Cascading Fallback + Per-Provider Circuit Breaker:** Separate non-retryable caller errors (`400`) from retryable provider faults (`429`/`503`/timeouts). Trip a provider's breaker (`CLOSED -> OPEN -> HALF_OPEN`) on repeated faults so subsequent requests skip the broken provider immediately rather than paying timeout latency on every call.
* **Cancellation-Safe SSE Streaming:** Stream `event: token` and `event: done` frames inside `try ... finally`, closing the upstream provider iterator on early disconnect (`GeneratorExit` or cancellation signal) and never silently switching providers mid-response after tokens have already been emitted.
