# PR Review: Leaky System Prompt PII, Unbounded Cost Retries & Silent Schema Coercion

An LLM integration that passes a happy-path mock unit test can still leak tenant secrets, burn through an API spend limit in seconds, break prompt-cache prefix stability, or inject fabricated records into downstream incident queues.

## What to Audit in LLM Gateway Diffs

1. **Complete Input Scrubbing & Prefix Hygiene:** Redacting only `user_query` is insufficient when `system_prompt` or conversation `history` interpolates tenant emails, customer IDs, or API tokens. Every prompt segment must pass through scrubbing **before** counting tokens, logging, or calling the provider—and placing per-user or per-request volatile values early in `system_prompt` also invalidates exact-prefix prompt caching for every downstream token.
2. **Bounded Retries & Exact `Decimal` Spend Caps:** Because LLMs are stateless across requests, an unbounded `while True:` loop that keeps appending `ValidationError` text re-transmits an ever-growing prompt on every iteration, compounding both prefill TTFT and input token spend while `float` accumulation drifts on micro-cent rates. Retries must enforce both `max_retries` and an exact `Decimal` cost ceiling.
3. **Strict Schema Enforcement (No Silent Coercion):** When token probabilities are flat or formatting breaks, models do not abstain—they emit invalid JSON or guessed tokens. Never bypass Pydantic v2 validation via `model_construct()` or catch parse failures to fabricate default domain outputs (`severity="low"`). Validation must fail loudly when bounded repair attempts are exhausted.

Inspect the diff in `llm_gateway_pr.py` and flag every real defect before approval.

## Recommended FDE Reading

* [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
* [JSON & Partial LLM Output Validation — Pydantic Docs](https://pydantic.dev/docs/validation/dev/concepts/json/)
* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
