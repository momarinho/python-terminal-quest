# Boss Fight: Resilient Structured LLM Gateway

Assemble a production-grade, framework-free **Resilient Structured LLM Gateway** across three focused modules: `sanitizer.py`, `router.py`, and `gateway.py`.

## Production FDE Framing & Definition of Done

In production, an LLM gateway is the single control boundary between application callers and probabilistic upstream models. A production-ready gateway satisfies five measurable guarantees with **zero silent failures**:
* **Context & Secret Hygiene:** Scrub PII and API tokens across `system_prompt`, `history`, and `current_query` before counting tokens, keying caches, or hitting providers, and preserve system instructions plus the latest user query when trimming stateless history.
* **Tenant-Isolated Exact Caching:** Serve repeated identical requests within `cache_ttl_sec` at `$0.000000` cost without cross-tenant or cross-schema leakage—even during upstream circuit outages.
* **Exact Unit Economics:** Enforce `max_request_cost_usd` pre-flight and across validation repair retries using `Decimal` arithmetic (`ledger_total_usd` captures every spent token, including failed validation retries and cancelled streams, while cache hits never bill the ledger).
* **Schema Integrity Under Token Uncertainty:** Never coerce malformed outputs or flat-distribution guesses into fake records—validate strictly with Pydantic v2 (`extra="forbid"`, `strict=True`) and bound repairs via `max_retries`.
* **Resilience & Clean Streaming:** Cascade across endpoints with circuit breakers on retryable upstream faults before tokens emit, stream `text/event-stream` frames cleanly, emit explicit `error` frames on mid-stream faults, and close upstream iterators cleanly on exit. (In live deployments, centralizing a gateway requires redundant replicas so the gateway never becomes a single point of failure; skip a standalone gateway hop for tiny single-provider scripts.)

## Behavioral Contracts & Invariants

### 1. `sanitizer.py` — Scrubbing, Trimming & `Decimal` Cost Math

* `ChatMessage(role: Literal["system", "user", "assistant"], content: str)` (frozen dataclass) and `ModelPricing(input_per_1k: Decimal, output_per_1k: Decimal)` (frozen dataclass).
* `BudgetExceededError(ValueError)`: raised when token budgets or USD cost limits are exceeded.
* `estimate_tokens(text: str) -> int`: returns `0` for empty strings, otherwise `math.ceil(len(text) / 4)`.
* `scrub_pii(text: str) -> str`
  * Redacts `Bearer <token>` (case-insensitive) -> `Bearer [TOKEN_REDACTED]`, API keys (`sk-`, `AIza`, `ghp_` + 8+ `[A-Za-z0-9_-]` chars) -> `[API_KEY_REDACTED]`, email addresses -> `[EMAIL_REDACTED]`, and CPF (`000.000.000-00`) or SSN (`000-00-0000`) IDs -> `[GOV_ID_REDACTED]`.
* `calculate_cost_usd(input_tokens: int, output_tokens: int, pricing: ModelPricing) -> Decimal`
  * Rejects negative token counts with `ValueError` and returns exact `Decimal` spend per 1,000 tokens quantized to `Decimal("0.000001")` (`ROUND_HALF_UP`).
* `trim_and_scrub_messages(system_prompt: str, history: list[ChatMessage], current_query: str, max_input_tokens: int) -> tuple[list[ChatMessage], int]`
  * **Pre-Flight Hygiene & Capacity Invariants:** Raises `BudgetExceededError` if `max_input_tokens < 0`. Scrubs `system_prompt`, every `history` turn, and `current_query` before counting tokens. Reserves capacity for scrubbed `system_prompt` and `current_query` (raising `BudgetExceededError` if they alone exceed `max_input_tokens`), fills remaining headroom newest-to-oldest, and returns `(chronological_messages, total_input_tokens)`.

### 2. `router.py` — Provider Ports, Circuit Breaker & SSE Framing

* `CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]`
* `ProviderCallError(RuntimeError)`: `__init__(self, provider: str, message: str, *, retryable: bool = True, status_code: int | None = None)`.
* `NoAvailableProviderError(RuntimeError)`: raised when all endpoints fail with retryable errors or have open circuits.
* `ProviderUsage(text: str, output_tokens: int)` (frozen dataclass).
* `GatewayProvider(Protocol)`: `complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ProviderUsage` and `stream_tokens(self, messages: list[ChatMessage], max_output_tokens: int) -> Iterator[str]`.
* `ProviderEndpoint(name: str, client: GatewayProvider, pricing: ModelPricing)` (frozen dataclass).
* `format_sse_event(event: str, data: dict[str, object] | str, event_id: str | None = None) -> str`
  * Emits optional `id: <event_id>\n`, `event: <event>\n`, and `data: <line>\n` lines (JSON-serializing `dict` payloads), terminated by `\n\n`.
* `ProviderCircuitBreaker(*, failure_threshold: int = 2, recovery_timeout_sec: float = 30.0, clock: Callable[[], float] = time.monotonic)`
  * Validates `failure_threshold >= 1` and `recovery_timeout_sec >= 0` (`ValueError` otherwise). Enforces `CLOSED -> OPEN -> HALF_OPEN` transitions via `state`, `allow_request()`, `record_success()`, and `record_failure()`.

### 3. `gateway.py` — `ResilientLlmGateway`, TTL Cache & Typed Repair Loop

* `StructuredRepairExhaustedError(RuntimeError)`
* `StructuredTriage(BaseModel)`: `ConfigDict(extra="forbid", strict=True)`, `severity: Literal["low", "medium", "high", "critical"]`, `summary: str = Field(min_length=5)`, `retryable: bool`, `actions: list[str] = Field(min_length=1)`.
* `StructuredGatewayResponse[ModelT: BaseModel]` (frozen dataclass): `provider`, `data`, `attempts`, `input_tokens`, `output_tokens`, `total_cost_usd`, `fallback_used`, `scrubbed_messages`, `cache_hit: bool = False`.
* `extract_json_object(raw_text: str) -> str`: isolates markdown fence contents when present and returns the trimmed first balanced JSON object `{...}` without breaking on braces inside quoted strings (`ValueError` if missing).
* `ResilientLlmGateway(endpoints: Sequence[ProviderEndpoint], *, cache_ttl_sec: float = 60.0, failure_threshold: int = 2, recovery_timeout_sec: float = 30.0, clock: Callable[[], float] = time.monotonic)`
  * Validates non-empty `endpoints` and `cache_ttl_sec >= 0` (`ValueError` otherwise). Exposes `@property ledger_total_usd -> Decimal`, `@property cache_hits -> int`, and `breaker_state(provider_name: str) -> CircuitState`.
  * `complete_structured[ModelT: BaseModel](*, tenant_id: str = "default", system_prompt: str, history: list[ChatMessage], current_query: str, schema: type[ModelT], max_input_tokens: int = 512, max_output_tokens: int = 256, max_retries: int = 2, max_request_cost_usd: Decimal | None = None) -> StructuredGatewayResponse[ModelT]`
    * **Validation & Scrubbing Invariant:** Validates `max_retries >= 0` and `max_request_cost_usd >= 0` (`ValueError` otherwise), then scrubs and trims messages via `trim_and_scrub_messages`.
    * **Tenant-Isolated TTL Cache Contract:** Keys cached completions by `tenant_id`, `schema`, scrubbed/trimmed `messages`, and `max_output_tokens`. On a fresh hit (`clock() - stored_at < cache_ttl_sec`), returns a copy of the validated model immediately (even if upstream circuits are `OPEN`) with `attempts=0`, `total_cost_usd=Decimal("0.000000")`, `fallback_used=False`, and `cache_hit=True`, incrementing `cache_hits` without changing `ledger_total_usd`. Expired entries miss and refresh on success; failed validations are never cached.
    * **Cost, Fallback & Repair Invariants:** On cache miss, rejects prompts whose pre-flight input cost exceeds `max_request_cost_usd` across active endpoints (`BudgetExceededError`). Cascades across open-allowed endpoints on retryable `ProviderCallError` (propagating `retryable=False` immediately, or raising `NoAvailableProviderError` if none succeed). Meters every provider call's exact `Decimal` cost into both request cost and `ledger_total_usd` even when validation fails, aborts with `BudgetExceededError` before issuing another repair call once `max_request_cost_usd` is reached, and feeds `str(exc)` into follow-up repair attempts up to `1 + max_retries` total calls before raising `StructuredRepairExhaustedError`.
  * `stream_sse(*, system_prompt: str, history: list[ChatMessage], current_query: str, max_input_tokens: int = 512, max_output_tokens: int = 256, is_cancelled: Callable[[], bool] | None = None, on_cancel: Callable[[str], None] | None = None) -> Iterator[str]`
    * Scrubs and trims inputs; cascades across open-allowed endpoints only before the first yielded token (`NoAvailableProviderError` if none succeed; `retryable=False` re-raises immediately).
    * Emits `token` frames (`{"provider": <name>, "delta": <tok>}`, `id: tok-<n>`), `done` frame (`{"provider": <name>, "tokens": <n>, "cost_usd": str(cost)}`, `id: done`), or mid-stream `error` frame (`{"provider": <name>, "message": str(exc)}`, `id: err`).
    * Bills actual streamed token cost into `ledger_total_usd`, invokes `on_cancel(<name>)` on `is_cancelled()` or `GeneratorExit`, and guarantees upstream stream `.close()` cleanup.

## Recommended FDE Reading

* [TypeAdapter API — Pydantic Docs](https://pydantic.dev/docs/validation/latest/api/pydantic/type_adapter/)
* [Structured outputs — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
