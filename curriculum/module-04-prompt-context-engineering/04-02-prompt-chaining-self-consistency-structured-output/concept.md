# Prompt Chaining, Self-Consistency & Bounded Structured Output

Production LLM workflows rarely rely on a single unvalidated completion. Instead, they combine **Prompt Chaining** (breaking work into verifiable stages), **Structured Output with Bounded Repair** (enforcing Pydantic v2 contracts), and **Self-Consistency** (sampling multiple reasoning paths and voting).

---

## 1. Bounded Validation Repair Loop (`extract_with_repair`)

When an LLM emits malformed JSON or violates a Pydantic v2 schema (`ConfigDict(extra="forbid")`), feeding the exact `ValidationError` back to the model lets it self-correct. However, repair loops **must be bounded**:

- Signature: `extract_with_repair(llm, prompt, schema, *, max_repairs=2) -> tuple[T, int]`
- Raise `ValueError` if `max_repairs < 0`.
- Attempt 0 runs `llm.complete(prompt, temperature=0.0)` and validates via `schema.model_validate_json(raw)`.
- On `ValidationError`, build a repair prompt containing the error details and retry up to `max_repairs` times (so at most `1 + max_repairs` total calls).
- Return `(validated_model, repair_attempts)` where `repair_attempts` is `0` when the first call succeeds.
- Raise `RepairExhaustedError` if all attempts fail validation.

---

## 2. Self-Consistency Majority Voting (`self_consistency_vote`)

Single-path Chain-of-Thought can fail due to sampling variance. **Self-Consistency** samples `num_samples` completions at `temperature > 0` and picks the majority answer:

- Signature: `self_consistency_vote(llm, prompt, *, num_samples=3, temperature=0.7, extractor=None) -> SelfConsistencyResult`
- Raise `ValueError` if `num_samples < 1`.
- Normalize each sample with `extractor(raw)` if provided, otherwise `raw.strip()`.
- Tally `vote_counts: dict[str, int]`.
- Select the candidate with the highest vote count. If multiple candidates tie for the top count, set `tie_broken = True` and pick the tied candidate that **appeared first** in sample order; otherwise `tie_broken = False`.

---

## 3. 3-Stage Prompt Chain (`run_triage_chain`)

`run_triage_chain(llm, raw_ticket, *, max_repairs=2, num_votes=3) -> ChainReport` orchestrates three gated stages:
1. **Stage 1 (Extract + Repair)**: Call `extract_with_repair` for `TicketExtraction` using a prompt containing `raw_ticket`.
2. **Stage 2 (Self-Consistency Routing Vote)**: Call `self_consistency_vote` with `num_samples=num_votes, temperature=0.7` using a prompt containing `extraction.ticket_id`, `extraction.category`, and `extraction.severity`.
3. **Stage 3 (Final Action)**: Call `llm.complete(action_prompt, temperature=0.0)` with a prompt containing `extraction.ticket_id` and `consensus.winner`, returning `raw.strip()` as `final_action`.
