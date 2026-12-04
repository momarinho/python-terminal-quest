# FDE Reference Notes — module-07

## 1. FDE Customer Framing & Definition of Done
- **Stateless cost-latency framing:** Explain to customers that LLMs have no server-side memory across turns; every request re-transmits the active context window (~4 chars/token, ~100 tokens ≈ 75 words). An advertised 100k–1M token window is an *acceptance* limit, not a comprehension guarantee.
- **Latency decomposition over raw averages:** Scope SLAs using `End-to-end latency = TTFT + (output_tokens - 1) * TPOT` (e.g., 400 ms TTFT + 199 × 25 ms TPOT ≈ 5.4 s). Streaming collapses perceived wait to TTFT; decode speed sets TPOT (25 ms ≈ 40 tok/s, 50 ms ≈ 20 tok/s).
- **Measurable Definition of Done (DoD):**
  - **Unit economics:** Hard per-request and per-tenant token/USD caps (`Decimal` accounting), target cache-hit ratio on static prefixes, and cost reduction via model routing without exceeding quality floor.
  - **Reliability & schema fidelity:** Bounded validation/repair retries with zero unvalidated JSON/Pydantic leakage and deterministic fallback on upstream 429/5xx/timeouts.
  - **Context & safety hygiene:** Pre-egress PII/secret redaction across system, history, and query; zero silent truncation of core instructions; Needle-in-a-Haystack or golden-set eval passing at target production prompt lengths.

## 2. Production Mechanisms, Failure Modes & Trade-Offs
- **Prefill vs. Decode & Serving Budgets:**
  - *Prefill* processes all prompt tokens in parallel (compute-bound, ~90%+ GPU math utilization), populates the KV cache, and governs **TTFT**. *Decode* generates tokens sequentially (memory-bandwidth-bound, ~20–40% GPU utilization), streaming weights + KV cache each step, and governs **TPOT** and **throughput**.
  - Bigger batches raise system throughput but degrade individual TTFT/TPOT. Continuous batching refills completed slots per decode step; chunked prefill interleaves decode steps so long prompts do not stall other users' inter-token latency (does not reduce total prefill FLOPs). PagedAttention (fixed ~16-token blocks) avoids contiguous KV over-allocation and enables shared prefix blocks.
  - *When NOT to over-engineer:* Skip disaggregated prefill/decode pools unless operating at large multi-GPU scale with strict dual TTFT/TPOT SLAs; KV network transfer and duplicated weights hurt smaller deployments.
- **Prompt Caching & Context Ordering:**
  - *Exact-prefix rule:* KV reuse requires byte-identical prefixes from token 0. Placing volatile data (timestamps, request IDs, user names) early invalidates caching for all downstream tokens. Order prompts strictly: **tools → system instructions → reference docs → few-shot examples → compacted/recent history → current query**.
  - *Economics:* Cache writes cost ~1.25× input rate while cache reads cost ~0.1× (~90% savings) within TTL (commonly 5 min default or 1 hr extended). Verify hits via provider cache-read/write token telemetry.
- **Lost in the Middle & Context Degradation:**
  - Recall follows a U-shaped curve: high at start and end, weak in the middle. Failures are *silent* (no API error; confident wrong/missing answers). Increasing context size worsens latency, cost, and context rot.
  - *Mitigations:* Send fewer, reranked chunks; fold chunks by relevance (`1, 3, 5, 7, 6, 4, 2`); keep the active task at the very end; duplicate critical grounding rules at start and end; or use extract-then-answer / map-reduce for multi-doc synthesis.
- **Context Compaction vs. Sliding Window:**
  - Naive sliding windows silently drop early facts (user identity, constraints). Compaction summarizes old turns only after crossing a capacity threshold (e.g., 80% window) while preserving system rules, primary goal, and the newest turns verbatim.
- **Token-Level Hallucination & Structured I/O:**
  - Models lack a native "abstain" operation: on flat probability distributions (e.g., ~12–14% spread across plausible years vs. 95% sharp peaks), sampling still emits confident grammar around guessed *fact tokens* (names, dates, IDs) and can compose plausible-looking fake citations.
  - *Autoregressive irreversibility:* Once a wrong early token (e.g., `"Yes"` vs. `"No"`) is emitted, all subsequent tokens condition on it. Setting `temperature=0` makes flat guesses repeatable, *not* accurate.
  - *Mitigations:* Ground facts in context, enforce JSON schemas/APIs rather than prompt-only formatting, inspect token logprobs or multi-sample agreement, and require intermediate reasoning before verdict tokens.
- **Token Streaming over SSE:**
  - Use HTTP `Content-Type: text/event-stream` pushing `data: <json>\n\n` frames and terminating with `data: [DONE]`. Prefer SSE over WebSockets for one-way token delivery (plain HTTP, automatic browser reconnect); use WebSockets only when true bidirectional messaging during generation is required.
- **LLM Routing & Gateway Trade-Offs:**
  - Frontier vs. small LLMs can differ by ~30× in output token price ($15 vs. $0.50 per 1M tokens). Keep router overhead <10% of target LLM latency (rules in μs, classifiers in ms, small LLM router <200 ms; never route with a frontier model). Never route on query length alone—short queries can be hard (`"Prove X"`) and long ones trivial (`"Summarize email"`). Separate single-turn routing from multi-step orchestration, always define fallbacks, and log route decisions.
  - *Gateway pattern:* Centralize provider translation, virtual keys, per-team rate/USD caps, guardrails, exact vs. semantic caching, retries/fallbacks, and telemetry.
  - *When NOT to use:* Skip a dedicated router for low traffic (a few thousand queries/day) or uniform difficulty—use one mid-tier model. Skip an LLM Gateway for a single small app using one provider and low volume; a gateway adds a hop and is a single point of failure requiring redundant replicas in production.

## 3. Stage-by-Stage Enrichment Map
- **07-01 (Briefing — LLM Economics & Failure Modes):** Frame stateless context windows, prefill/decode split (`TTFT + (N-1)*TPOT`), U-shaped attention loss, token-level hallucination mechanics, and why a lightweight gateway/schema layer beats opaque frameworks.
- **07-02 (Token/USD Budgets & PII Scrubbing):** Enforce hard token/USD ceilings before provider calls, preserve system + goal + latest turns when trimming history (avoiding silent fact loss), and apply gateway-edge PII/secret redaction across system, history, and query.
- **07-03 (Structured Outputs & Repair Loop):** Explain why prompt-only JSON requests fail under flat distributions and autoregressive lock-in; strip Markdown fences, validate strictly with Pydantic v2, and inject `ValidationError` into a bounded repair loop without infinite retries.
- **07-04 (Provider Fallback Router & SSE Streaming):** Apply <10% router latency budgets, difficulty/intent signals over length, cascaded fallbacks + circuit breakers for resilience, and `text/event-stream` (`data:` + `[DONE]`) SSE streaming with clean cancellation.
- **07-05 (PR Review — LLM Gateway):** Audit diffs for three real production defects: unredacted PII in `system_prompt` (which also breaks stable prefix assumptions if user-specific), unbounded retry loops lacking USD caps, and silent schema coercion hiding hallucinations.
- **07-06 (Perf Budget — Cost & p95 Latency):** Optimize failing gateway budgets by reordering prompts for exact-prefix cache hits (stable prefix first, volatile query last), compacting/trimming bloated context to cut prefill TTFT, and tuning fallback/routing thresholds.
- **07-07 (Boss — Resilient Structured LLM Gateway):** Combine gateway request lifecycle (auth/budget → PII scrub → cache check → route/fallback → bounded Pydantic repair loop → SSE stream → exact `Decimal` cost accounting) with zero silent failures.

## 4. Verified Reading Links
- [How does the Context Window work?](https://outcomeschool.com/blog/context-window)
- [What is the Lost in the Middle Problem in LLMs and How to Fix It?](https://outcomeschool.com/blog/lost-in-the-middle-problem-in-llms)
- [Why Do LLMs Hallucinate? The Token-Level Explanation](https://outcomeschool.com/blog/why-do-llms-hallucinate-the-token-level-explanation)
- [How does Token Streaming work?](https://outcomeschool.com/blog/how-does-token-streaming-work)
- [What is LLM Routing? How to Send Each Query to the Right LLM](https://outcomeschool.com/blog/llm-routing)
- [What is Context Engineering?](https://outcomeschool.com/blog/context-engineering)
- [How does context compaction work?](https://outcomeschool.com/blog/how-does-context-compaction-work)
- [How does Prompt Caching work?](https://outcomeschool.com/blog/how-does-prompt-caching-work)
- [Prefill vs Decode: LLM Inference Optimization](https://outcomeschool.com/blog/prefill-vs-decode-llm-inference-optimization)
- [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)

## Primary Official Sources (Verified)
- **Anthropic — Prompt Caching (`cache_control`):** [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
  - *Key mechanics:* Cache static prompt prefixes using top-level automatic caching (`cache_control: {"type": "ephemeral"}`, shifting the breakpoint forward across multi-turn chats) or explicit content-block breakpoints with 5-minute default or 1-hour TTLs; monitor cache read/write token counts in `usage`.
  - *Stage mapping:* **07-05** (detecting user-specific prefix busting in `system_prompt`), **07-06** (reordering prompts for exact-prefix cache hits and TTFT/USD optimization), **07-07** (cache-aware gateway request lifecycle).
- **Anthropic — Effective Context Engineering:** [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
  - *Key mechanics:* Treat context as a finite attention budget—curate the smallest set of high-signal tokens to prevent context rot over multi-turn horizons. Write system prompts at the "right altitude," design token-efficient tools, prefer just-in-time retrieval over pre-loading, and use compaction, structured note-taking, or sub-agent context isolation for long-horizon tasks.
  - *Stage mapping:* **07-01** (context rot & attention budget framing), **07-02** (compaction/trimming while preserving core goal and recent turns), **07-06** (cutting bloated prefill context to meet p95 TTFT).
- **Pydantic v2 — `TypeAdapter` & JSON Validation:**
  - [TypeAdapter API — Pydantic Docs](https://pydantic.dev/docs/validation/latest/api/pydantic/type_adapter/)
  - [JSON & Partial LLM Output Validation — Pydantic Docs](https://pydantic.dev/docs/validation/dev/concepts/json/)
  - *Key mechanics:* Instantiate `TypeAdapter(T)` once outside hot paths to run `validate_python` / `validate_json` on non-`BaseModel` types (generics, unions, `TypedDict`, dataclasses); use `BaseModel.model_validate_json()` for fast Rust-backed JSON parsing and `TypeAdapter.validate_json(..., experimental_allow_partial=...)` or `pydantic_core.from_json(allow_partial=True)` when handling partial/streaming LLM JSON.
  - *Stage mapping:* **07-03** (strict Pydantic v2 validation & `ValidationError`-driven repair loop), **07-05** (catching silent schema coercion), **07-07** (typed gateway response validation).
- **OpenAI — Structured Outputs:** [Structured model outputs — OpenAI API](https://developers.openai.com/api/docs/guides/structured-outputs)
  - *Key mechanics:* Constrained JSON Schema decoding (`responses.parse(..., text_format=MyBaseModel)` or `json_schema` with strict schemas) guarantees required fields, types, and enums for completed non-refusal outputs; applications still must explicitly handle refusals, incomplete responses, API errors, and domain/business-rule validation beyond JSON Schema.
  - *Stage mapping:* **07-03** (native schema enforcement vs. prompt-only JSON + handling incomplete/refusal edge cases), **07-04** (provider translation differences), **07-07** (end-to-end structured gateway contract).
- **Anthropic — Structured Outputs:** [Structured outputs — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
  - *Key mechanics:* Enforce schema compliance via `output_config.format` (`type: "json_schema"`) or `client.messages.parse()` with `pydantic.BaseModel`, and pair with `strict: true` on tool definitions (`tools[].strict`) so both text responses and tool inputs conform via constrained decoding without schema-violation retries.
  - *Stage mapping:* **07-03** (constrained decoding vs. repair retries), **07-04** (cross-provider structured output normalization), **07-07** (resilient structured LLM gateway).
