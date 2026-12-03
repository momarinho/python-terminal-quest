# Structured Outputs with Pydantic v2 & Validation Repair Loop

Even when instructed to *"return JSON only"*, LLMs frequently wrap payloads in markdown fences (```` ```json ... ``` ````), append trailing notes containing braces, hallucinate extra fields, or violate enum/type constraints (`"severity": "urgent"` or `"retryable": "true"`).

## 1. String-Aware JSON Extraction (`extract_json_block`)

* If a markdown code fence (```` ```json ... ``` ```` or ```` ``` ... ``` ````) is present, search inside the fenced body; otherwise search the raw text.
* Scan from the first `{` tracking brace depth while ignoring `{` and `}` inside quoted JSON strings (respecting `\"` escapes) until depth returns to `0`.
* Raise `ValueError` if no complete JSON object `{...}` is found.

## 2. Strict Pydantic v2 Schema (`IncidentTriage`)

* Configure `model_config = ConfigDict(extra="forbid", strict=True)` so unknown keys and silent string-to-bool coercions (`"true"` instead of `true`) are rejected immediately.
* Fields:
  * `severity: Literal["low", "medium", "high", "critical"]`
  * `root_cause: str = Field(min_length=5)`
  * `retryable: bool`
  * `action_items: list[str] = Field(min_length=1)`

## 3. Bounded Validation Repair Loop

* `LlmClient` (`Protocol`): `complete(self, prompt: str) -> str`.
* `StructuredOutputExhaustedError(RuntimeError)`: raised when valid output is not produced within `1 + max_retries` total attempts.
* `generate_structured_output[ModelT: BaseModel](client: LlmClient, base_prompt: str, schema: type[ModelT], *, max_retries: int = 2) -> tuple[ModelT, int]`:
  * Raise `ValueError` if `max_retries < 0`.
  * Call `client.complete(prompt)` up to `1 + max_retries` times.
  * Extract the JSON block and call `schema.model_validate_json(json_text)`.
  * On `ValidationError` or `ValueError`, build a repair prompt quoting `base_prompt` and `str(exc)` so the model can fix the exact field or syntax error on the next attempt.
  * Return `(validated_model, attempts_used)` on success, or raise `StructuredOutputExhaustedError` after exhausting retries.
* `generate_structured_triage(client: LlmClient, event_summary: str, max_retries: int = 2) -> tuple[IncidentTriage, int]`: delegates to `generate_structured_output` using `IncidentTriage`.
