# Boss Fight: Cache-Aware Context Engineering & Structured Extraction Engine

Combine every Module 4 discipline into a single production-grade engine (`ContextExtractionEngine`):

---

## 1. Architecture & Invariants

1. **PII Redaction (`redact_pii(text: str) -> str`)**:
   - Replace email addresses (`[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`) with `[REDACTED_EMAIL]`.
   - Replace US SSNs (`\b\d{3}-\d{2}-\d{4}\b`) with `[REDACTED_SSN]`.
   - Applied to all turn contents, pinned facts, and the incoming `user_query` before prompting.
2. **Cache-Stable Static Prefix**:
   - First message is always `{"role": "system", "content": ...}` built from `system_instructions`, canonically sorted `tools` (`sorted` by `name`, `json.dumps(..., sort_keys=True, separators=(",", ":"))`), and `few_shot_examples`.
   - Volatile fields (`request_id`, `timestamp_iso`, `user_query`) live exclusively in the trailing `user` message.
3. **Deterministic Context Compaction (`max_tokens`, `recent_turns_to_keep`)**:
   - Mandatory base messages = `[static_system_prefix]` + optional `PINNED_FACTS:` system message (from `pinned_facts` + `pinned=True` turns).
   - Raise `ContextBudgetError` if mandatory base messages + final user message exceed `max_tokens`.
   - Preserve up to `recent_turns_to_keep` recent non-pinned turns verbatim; fold older non-pinned turns into `[COMPACTED_HISTORY] role: content[:60] | ...` and evict/trim if needed so initial `total_tokens <= max_tokens`.
4. **Bounded Structured Extraction (`TicketDecision`, `max_repairs`)**:
   - Validate LLM JSON output against `TicketDecision` (`extra="forbid"`).
   - On `ValidationError`, append assistant raw output + user repair feedback to the tail (keeping the static prefix intact) up to `max_repairs` times; raise `RepairExhaustedError` if exhausted.
5. **Prefix Cache & Cost Telemetry (`EngineMetrics`)**:
   - Every LLM call (initial + any repair calls) is scored against `PrefixCacheTracker(min_prefix_tokens=8)` using `UNCACHED_PER_1K = Decimal("0.003")` and `CACHED_PER_1K = Decimal("0.0003")`.
   - `process(...)` returns `EngineResult(decision=..., repair_attempts=..., messages=..., compacted_summary=..., cache_metrics=...)`.
