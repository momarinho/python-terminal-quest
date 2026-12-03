# Boss Fight: Resilient Structured LLM Gateway

Assemble a production-grade, framework-free **Resilient Structured LLM Gateway** across three focused modules: `sanitizer.py`, `router.py`, and `gateway.py`.

## 1. `sanitizer.py` — Scrubbing, Trimming & `Decimal` Cost Math

* `ChatMessage(role, content)` (frozen dataclass) & `ModelPricing(input_per_1k, output_per_1k)` (frozen dataclass).
* `BudgetExceededError(ValueError)`.
* `estimate_tokens(text: str) -> int`: `0` when empty, else `math.ceil(len(text) / 4)`.
* `scrub_pii(text: str) -> str`: redact `Bearer <token>` -> `Bearer [TOKEN_REDACTED]`, API keys (`sk-`, `AIza`, `ghp_` + 8+ chars) -> `[API_KEY_REDACTED]`, emails -> `[EMAIL_REDACTED]`, and CPF/SSN IDs -> `[GOV_ID_REDACTED]`.
* `calculate_cost_usd(input_tokens: int, output_tokens: int, pricing: ModelPricing) -> Decimal`: validate non-negative counts (`ValueError`) and return exact `Decimal` quantized to `Decimal("0.000001")` (`ROUND_HALF_UP`).
* `trim_and_scrub_messages(system_prompt, history, current_query, max_input_tokens) -> tuple[list[ChatMessage], int]`: scrub all inputs before counting tokens, reserve capacity for scrubbed `system_prompt` + `current_query` (raising `BudgetExceededError` if exceeded or `max_input_tokens < 0`), fill remaining tokens newest-to-oldest, and return `(chronological_messages, total_input_tokens)`.

## 2. `router.py` — Provider Ports, Circuit Breaker & SSE Framing

* `ProviderCallError(RuntimeError)` with `provider`, `retryable: bool = True`, and `status_code: int | None = None`; `NoAvailableProviderError(RuntimeError)`.
* `ProviderUsage(text: str, output_tokens: int)` (frozen dataclass).
* `GatewayProvider(Protocol)` with `complete(messages, max_output_tokens) -> ProviderUsage` and `stream_tokens(messages, max_output_tokens) -> Iterator[str]`.
* `ProviderEndpoint(name, client, pricing)` (frozen dataclass).
* `ProviderCircuitBreaker`: `CLOSED -> OPEN -> HALF_OPEN` using `failure_threshold`, `recovery_timeout_sec`, and injectable `clock`.
* `format_sse_event(event, data, event_id=None) -> str`: format SSE frames (`id:`, `event:`, `data:`, ending with `\n\n`).

## 3. `gateway.py` — `ResilientLlmGateway` & Typed Repair Loop

* `StructuredTriage(BaseModel)` with `ConfigDict(extra="forbid", strict=True)`, `severity: Literal["low", "medium", "high", "critical"]`, `summary: str = Field(min_length=5)`, `retryable: bool`, `actions: list[str] = Field(min_length=1)`.
* `StructuredRepairExhaustedError(RuntimeError)` and `StructuredGatewayResponse[ModelT: BaseModel]` dataclass (`provider`, `data`, `attempts`, `input_tokens`, `output_tokens`, `total_cost_usd`, `fallback_used`, `scrubbed_messages`).
* `extract_json_object(raw_text: str) -> str`: strip markdown fences if present and extract the first string-aware balanced `{...}` object (`ValueError` if missing).
* `ResilientLlmGateway(endpoints, *, failure_threshold=2, recovery_timeout_sec=30.0, clock=time.monotonic)`:
  * `ledger_total_usd` (`Decimal`) tracks cumulative exact spend across all provider calls (including failed validation retries and streams).
  * `complete_structured(...)`: scrubs & trims inputs, enforces `max_request_cost_usd` (raising `BudgetExceededError` if pre-flight input cost already exceeds cap or if repair retries exceed `max_request_cost_usd`), cascades across open-allowed endpoints on retryable `ProviderCallError` (re-raising `retryable=False` immediately), and runs a bounded repair loop (`1 + max_retries` total attempts) interpolating `str(exc)` on `ValidationError`/`ValueError` until valid or `StructuredRepairExhaustedError`.
  * `stream_sse(...)`: scrubs & trims inputs, cascades only before the first yielded token, emits `token`/`done` (or mid-stream `error`) SSE frames, records actual token cost into `ledger_total_usd` in `finally:`, invokes `on_cancel(provider_name)` on `is_cancelled()` or `GeneratorExit`, and always closes the upstream stream.
