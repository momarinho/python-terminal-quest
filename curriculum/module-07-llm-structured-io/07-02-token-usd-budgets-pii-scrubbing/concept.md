# Token & USD Budgets, Deterministic Trimming & PII Scrubbing

Sending raw support transcripts straight to a commercial LLM API leaks customer PII, exposes internal tokens, and blows through context-window and USD spend limits.

## Why Naive Prompt Handling Fails in Production

* **Stateless Re-Transmission:** LLMs retain no server-side state across turns; every request re-transmits the full active context window (~4 characters/token, ~100 tokens ≈ 75 words). Leaving history unbounded compounds input token spend and prefill latency (TTFT) on every turn.
* **Acceptance vs. Comprehension (Context Degradation):** An advertised 100k+ token window only guarantees the API *accepts* the payload—recall follows a U-shaped curve (*Lost in the Middle*), silently dropping facts buried mid-transcript.
* **Naive Sliding-Window Loss:** Dropping turns from the front indiscriminately—or letting truncation cut into instructions—silently deletes system rules, primary user constraints, or the active query. Reserving budget for `system_prompt` and `current_query` first before keeping newest-to-oldest history prevents silent instruction loss and mirrors the preservation guarantees of threshold-based context compaction.
* **Gateway-Edge Hygiene & Prefix Stability:** Redacting PII across all prompt segments before counting tokens prevents leaks into upstream APIs and telemetry logs while ensuring `Decimal` budget math matches the exact dispatched text. In production gateways, keeping volatile user-specific data out of the static system prefix also protects prompt-cache hit rates.

## Behavioral Contracts & Invariants (`prompt_guard.py`)

### 1. Pre-Flight PII & Secret Redaction

* `scrub_pii(text: str) -> str`
  * **Zero-Leak Invariant:** Every text source (`system_prompt`, each `history` message, and `current_query`) must be scrubbed **before** token estimation, cost calculation, or outgoing message assembly.
  * **Redaction Contracts:**
    * HTTP `Bearer <token>` credentials (case-insensitive `Bearer` prefix followed by token characters) -> `Bearer [TOKEN_REDACTED]`
    * Recognizable API keys (`sk-`, `AIza`, or `ghp_` followed by 8 or more `[A-Za-z0-9_-]` characters) -> `[API_KEY_REDACTED]`
    * Email addresses -> `[EMAIL_REDACTED]`
    * Government IDs in CPF (`000.000.000-00`) or SSN (`000-00-0000`) format -> `[GOV_ID_REDACTED]`

### 2. Token Estimation & Exact `Decimal` Cost Accounting

* `ChatMessage(role: Literal["system", "user", "assistant"], content: str)` (frozen dataclass).
* `ModelPricing(input_per_1k: Decimal, output_per_1k: Decimal)` (frozen dataclass).
* `estimate_tokens(text: str) -> int`
  * Returns `0` for an empty string, otherwise `math.ceil(len(text) / 4)`.
* `estimate_request_cost_usd(input_tokens: int, max_output_tokens: int, pricing: ModelPricing) -> Decimal`
  * **Input Validation:** Raises `ValueError` if `input_tokens < 0` or `max_output_tokens < 0`.
  * **Precision Invariant:** Computes exact USD spend from per-1,000-token `input_per_1k` and `output_per_1k` rates using `Decimal` arithmetic (never binary `float`), quantized to `Decimal("0.000001")` with `ROUND_HALF_UP`.

### 3. Budgeted Prompt Assembly & Deterministic Trimming

* `BudgetExceededError(ValueError)`: raised when mandatory prompt components exceed configured limits.
* `BudgetedPrompt(messages: list[ChatMessage], input_tokens: int, reserved_cost_usd: Decimal)` (frozen dataclass).
* `prepare_budgeted_prompt(system_prompt: str, history: list[ChatMessage], current_query: str, max_tokens: int, *, pricing: ModelPricing | None = None, max_cost_usd: Decimal | None = None, max_output_tokens: int = 0) -> BudgetedPrompt`
  * **Configuration Invariants:** `max_tokens` and `max_output_tokens` must be non-negative (`ValueError` otherwise). Whenever `max_cost_usd` is provided, `pricing` must be non-`None` and `max_cost_usd >= Decimal("0")` (`ValueError` otherwise).
  * **Mandatory Segment Invariant:** Scrubbed `system_prompt` and scrubbed `current_query` are never dropped. If their combined token count exceeds `max_tokens`—or if their combined input tokens plus reserved `max_output_tokens` exceed `max_cost_usd`—raise `BudgetExceededError`.
  * **Recency & Ordering Invariant:** Remaining token and USD headroom is allocated to scrubbed `history` turns from **newest to oldest** (skipping turns that do not fit within both caps). Returned `messages` preserve chronological order with the scrubbed `"system"` message first, kept history turns in order, and the scrubbed `"user"` query last.
  * **Accounting Invariant:** `input_tokens` equals the sum of `estimate_tokens(m.content)` across returned `messages`. `reserved_cost_usd` is `estimate_request_cost_usd(input_tokens, max_output_tokens, pricing)` when `pricing` is provided, or `Decimal("0.000000")` when `pricing is None`.
* `trim_conversation_history(system_prompt: str, history: list[ChatMessage], current_query: str, max_tokens: int) -> list[ChatMessage]`
  * Preserves the same scrubbing, mandatory-segment, and recency-trimming guarantees under `max_tokens`, returning the resulting `list[ChatMessage]`.

## Recommended FDE Reading

* [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
* [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
* [How does context compaction work?](https://outcomeschool.com/blog/how-does-context-compaction-work)
