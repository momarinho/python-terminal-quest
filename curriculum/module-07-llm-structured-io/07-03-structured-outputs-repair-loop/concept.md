# Structured Outputs with Pydantic v2 & Validation Repair Loop

Even when instructed to *"return JSON only"*, LLMs frequently wrap payloads in markdown fences (```` ```json ... ``` ````), append trailing notes containing braces, hallucinate extra fields, or violate enum/type constraints (`"severity": "urgent"` or `"retryable": "true"`).

## Why Prompt-Only JSON Fails in Production

* **No Native "Abstain" Operation:** Next-token predictors always sample from a distribution over vocabulary tokens. When probability mass is flat across plausible values (for instance, ~12–14% spread across candidate labels rather than a 95% peak), the model still emits fluent JSON syntax around guessed values instead of pausing.
* **Autoregressive Irreversibility:** Once a wrong early token (such as an invalid enum or premature wrapper text) is emitted, every subsequent token conditions on it. Lowering `temperature=0` makes flat guesses deterministic and repeatable, **not** accurate.
* **Zero Silent Coercion:** Catching `ValidationError` to substitute defaults or calling `model_construct()` masks schema drift and turns probabilistic mistakes into corrupted production records. Ground facts in context, validate strictly with Pydantic v2, and feed exact validation errors back into a **bounded** repair loop—failing loudly when retries run out so cost and latency never spiral.

## Behavioral Contracts & Invariants (`structured_llm.py`)

### 1. String-Aware JSON Extraction

* `extract_json_block(raw_text: str) -> str`
  * **Fence-First Invariant:** When `raw_text` contains a markdown code fence (```` ```json ... ``` ```` or ```` ``` ... ``` ````), isolate the fenced body before locating the JSON object; otherwise inspect `raw_text` directly.
  * **Balanced Span Invariant:** Return the trimmed substring of the first complete top-level `{...}` JSON object, ignoring `{` and `}` characters inside quoted JSON string literals (including escaped quotes `\"` and escaped backslashes `\\`) and ignoring any trailing commentary or braces after the object closes.
  * **Failure Contract:** Raise `ValueError` if no opening brace or complete balanced `{...}` object exists.

### 2. Strict Pydantic v2 Schema

* `IncidentTriage(BaseModel)`
  * **Strict Validation Invariant:** Configured with `ConfigDict(extra="forbid", strict=True)` so unknown fields are rejected and loose coercions (such as `"true"` for a `bool`) fail validation rather than passing silently.
  * **Field Contracts:**
    * `severity: Literal["low", "medium", "high", "critical"]`
    * `root_cause: str = Field(min_length=5)`
    * `retryable: bool`
    * `action_items: list[str] = Field(min_length=1)`

### 3. Bounded Validation Repair Loop

* `LlmClient(Protocol)`: defines `complete(self, prompt: str) -> str`.
* `StructuredOutputExhaustedError(RuntimeError)`: raised when valid structured output is not obtained within the allowed attempt budget.
* `generate_structured_output[ModelT: BaseModel](client: LlmClient, base_prompt: str, schema: type[ModelT], *, max_retries: int = 2) -> tuple[ModelT, int]`
  * **Retry Bound Invariant:** `max_retries` must be `>= 0` (`ValueError` otherwise). The gateway may invoke `client.complete(...)` at most `1 + max_retries` times total.
  * **Validation Contract:** Each raw completion must pass both `extract_json_block` and strict JSON validation against `schema` (`schema.model_validate_json(...)`).
  * **Diagnostic Feedback Invariant:** When extraction raises `ValueError` or schema validation raises `ValidationError`, the next prompt sent to `client` must preserve `base_prompt` and include the exact diagnostic (`str(exc)`) so the model sees which syntax, field, or type failed.
  * **Outcome Contract:** Returns `(validated_model, attempts_used)` (1-indexed) on the first valid response, or raises `StructuredOutputExhaustedError` once `1 + max_retries` attempts are exhausted.
* `generate_structured_triage(client: LlmClient, event_summary: str, max_retries: int = 2) -> tuple[IncidentTriage, int]`
  * Validates an incident summary into `IncidentTriage` through `generate_structured_output`, preserving `max_retries` semantics and returning `(IncidentTriage, attempts_used)`.

## Recommended FDE Reading

* [JSON & Partial LLM Output Validation — Pydantic Docs](https://pydantic.dev/docs/validation/dev/concepts/json/)
* [Structured outputs — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
* [Why Do LLMs Hallucinate? The Token-Level Explanation](https://outcomeschool.com/blog/why-do-llms-hallucinate-the-token-level-explanation)
