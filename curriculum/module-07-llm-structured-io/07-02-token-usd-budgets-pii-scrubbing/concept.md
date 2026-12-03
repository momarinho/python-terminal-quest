# Token & USD Budgets, Deterministic Trimming & PII Scrubbing

Sending raw support transcripts straight to a commercial LLM API leaks customer PII, exposes internal tokens, and blows through context-window and USD spend limits.

## 1. Zero-PII Pre-Flight Scrubbing (`scrub_pii`)

Scrub sensitive patterns across **all three** text sources (`system_prompt`, every `history` turn, and `current_query`) **before** measuring token counts, computing costs, or building the outgoing payload:
* HTTP `Bearer <token>` headers (case-insensitive `Bearer\s+[A-Za-z0-9._~+/=-]+`) -> `Bearer [TOKEN_REDACTED]`
* Recognizable API keys (`sk-`, `AIza`, or `ghp_` followed by 8+ `[A-Za-z0-9_-]` characters) -> `[API_KEY_REDACTED]`
* Email addresses -> `[EMAIL_REDACTED]`
* Government IDs (CPF `000.000.000-00` or SSN `000-00-0000`) -> `[GOV_ID_REDACTED]`

## 2. Exact Token & `Decimal` USD Accounting

* `estimate_tokens(text: str) -> int`: return `0` for empty strings, otherwise `math.ceil(len(text) / 4)`.
* `ModelPricing` (frozen dataclass): `input_per_1k: Decimal`, `output_per_1k: Decimal`.
* `estimate_request_cost_usd(input_tokens: int, max_output_tokens: int, pricing: ModelPricing) -> Decimal`:
  * Raise `ValueError` if `input_tokens < 0` or `max_output_tokens < 0`.
  * Compute `(Decimal(input_tokens) * pricing.input_per_1k + Decimal(max_output_tokens) * pricing.output_per_1k) / Decimal(1000)` and quantize to `Decimal("0.000001")` using `ROUND_HALF_UP`.

## 3. Deterministic History Trimming (`prepare_budgeted_prompt` & `trim_conversation_history`)

* `BudgetExceededError(ValueError)`: raised when the scrubbed `system_prompt` + `current_query` (plus reserved `max_output_tokens` cost when `max_cost_usd` is configured) already exceed `max_tokens` or `max_cost_usd`.
* `BudgetedPrompt` (frozen dataclass): `messages: list[ChatMessage]`, `input_tokens: int`, `reserved_cost_usd: Decimal`.
* `prepare_budgeted_prompt(system_prompt, history, current_query, max_tokens, *, pricing=None, max_cost_usd=None, max_output_tokens=0) -> BudgetedPrompt`:
  1. Validate `max_tokens >= 0`, `max_output_tokens >= 0`, and when `max_cost_usd is not None`, require `pricing is not None` and `max_cost_usd >= Decimal("0")` (raise `ValueError` otherwise).
  2. Scrub `system_prompt` and `current_query`; verify base tokens `<= max_tokens` and base reserved USD cost `<= max_cost_usd` (if set), raising `BudgetExceededError` otherwise.
  3. Walk `history` from **newest to oldest**: scrub each turn and include it only if adding its tokens stays within **both** `max_tokens` and `max_cost_usd` (if set). Restore chronological order between the scrubbed `system` message first and scrubbed `user` query last.
  4. Return `BudgetedPrompt` with the kept messages, total `input_tokens`, and `reserved_cost_usd` (`Decimal("0.000000")` when `pricing is None`).
* `trim_conversation_history(system_prompt, history, current_query, max_tokens) -> list[ChatMessage]`: delegates to `prepare_budgeted_prompt(...).messages`.
