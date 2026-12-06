# Context Engineering & Deterministic Context Compaction

As multi-turn agent sessions grow, dumping raw transcripts into the prompt causes **context rot**, attention dilution, and token-budget overflows. **Deterministic Context Compaction** keeps the model's working memory sharp and bounded.

---

## 1. Priority Tiers in a Compacted Window

A production compactor enforces a strict hierarchy when assembling `messages: list[dict[str, str]]`:

1. **System Prompt (Immutable)**: Always first (`{"role": "system", "content": system_prompt}`).
2. **Pinned Facts (Invariant State)**: Explicit `pinned_facts` plus any `Turn` with `pinned=True` (formatted as `f"[{turn.role}] {turn.content}"`). If non-empty, emitted as a system message:
   ```
   PINNED_FACTS:
   - <fact_1>
   - <fact_2>
   ```
   If the system prompt + pinned facts alone exceed `max_tokens`, raise `ContextBudgetError`.
3. **Compacted History Summary**: Stale non-pinned turns older than the recent window are folded into a single system message:
   `"[COMPACTED_HISTORY] " + " | ".join(f"{t.role}: {t.content[:60]}" for t in stale)`
4. **Recent Turns (Verbatim)**: Up to `recent_turns_to_keep` trailing non-pinned turns are kept verbatim at the tail.

---

## 2. Budget Enforcement Rules

- Token counting uses `TokenEstimator.count_tokens(text)` (defaulting to `WhitespaceTokenEstimator`, which returns `len(text.split())`).
- If `base + summary + recent` exceeds `max_tokens`:
  1. First, evict the oldest turn from the recent window into the `stale` summary list and recompute.
  2. If `recent` is already empty and the summary still overflows `max_tokens`, trim words from the end of the summary until it fits (or omit the summary if not even `"[COMPACTED_HISTORY]"` fits).
- `CompactedContext` reports `messages`, `pinned_facts`, `compacted_summary`, `dropped_turn_count`, `kept_recent_count`, and `total_tokens` (`<= max_tokens`).
