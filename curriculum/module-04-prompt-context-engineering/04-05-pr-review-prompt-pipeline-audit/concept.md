# PR Review: Auditing a Production Prompt Pipeline

When reviewing a prompt-engineering pull request, treat **prompt layout and retry control** with the same rigor as database queries and API handlers. Three silent production killers show up repeatedly in real FDE code reviews:

---

## 1. Cache-Busting Dynamic Prefixes

Provider **prompt caching** works by matching an exact leading token prefix across requests.
- Placing `datetime.now()` at line 1 of the system prompt ensures **every single request has a unique prefix**, dropping cache hits to 0%.
- Shuffling tool definitions (`random.shuffle(tools)`) on every call changes the token sequence of the prefix even when the tools themselves haven't changed.

**Fix:** Keep static instructions and **canonically sorted** tool schemas at the very top of the prompt. Move per-request timestamps or metadata to the **tail** (user message).

---

## 2. Unbounded Validation Repair Loops

Feeding a Pydantic `ValidationError` back to the LLM is an effective **bounded** self-correction pattern—*if and only if* it has a strict ceiling (`max_repairs`). An unbounded `while True:` loop turns a stubborn model output or malformed prompt into an infinite bill and a hung worker.

---

## 3. PII in Shared System Prompts

Interpolating raw customer PII (`email`, `ssn`) into the system prompt:
1. Leaks sensitive data into system-prompt telemetry, trace viewers, and evaluation logs.
2. Makes the prefix **user-specific**, preventing cross-request prompt-cache sharing.

**Fix:** Redact/mask PII before prompting or pass only minimal, non-sensitive identifiers in the dynamic user tail.
