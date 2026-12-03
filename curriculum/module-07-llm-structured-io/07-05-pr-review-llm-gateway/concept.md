# PR Review: Leaky System Prompt PII, Unbounded Cost Retries & Silent Schema Coercion

An LLM integration that passes a happy-path mock test can still leak tenant secrets, burn through an API spend limit in seconds, or inject fabricated records into downstream incident queues.

## What to Audit in LLM Gateway Diffs

1. **Complete Input Scrubbing:** Redacting only `user_query` is insufficient when `system_prompt` or conversation `history` interpolates tenant emails, customer IDs, or API tokens. Every prompt segment must pass through scrubbing **before** counting tokens or calling the provider.
2. **Bounded Retries & Exact `Decimal` Spend Caps:** Unbounded loops (`while True:`) that keep appending `ValidationError` messages inflate prompt tokens on every iteration and can rack up catastrophic API bills. Retries must enforce both `max_retries` and an exact `Decimal` cost ceiling.
3. **Strict Schema Enforcement (No Silent Coercion):** Never bypass Pydantic v2 validation via `model_construct()` or catch parse failures to fabricate default domain outputs (`severity="low"`). Validation must fail loudly when repair attempts are exhausted.

Inspect the diff in `llm_gateway_pr.py` and flag every real defect before approval.
