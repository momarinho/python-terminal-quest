## Write the Test: Multi-Tenant & Grounded Citation Regression Suite

In this `WRITE_THE_TEST` stage, you act as the **Staff Reviewer** writing regression tests in `test_regression.py` against the reference engine in `rag_reference.py`.

### FDE Production Framing & Failure Modes
In production RAG deployments, regressions are silent: an engine with broken ACL filters, missing grounding checks, or an unpartitioned semantic cache still returns fluent `200 OK` answers—while leaking confidential tenant records or fabricating `[doc_id:idx]` sources. Before trusting any prompt or index change, FDE teams pair a golden evaluation set (`>=20` real user questions per document archetype) with automated CI regression gates covering three high-severity failure modes:
1. **Cross-tenant leakage:** Unauthorized tenant documents must never leak across lexical (BM25), vector, RRF fusion, reranked outputs, or semantic cache lookups—even when another tenant marks a document `"public"`.
2. **Hallucinated citations:** An LLM inventing plausible `[doc_id:idx]` tags absent from the retrieved authorized shortlist must trigger immediate abstention rather than reaching the customer.
3. **Uncited / unsupported claims & exception misses:** A generator that attaches a valid citation to one sentence while appending an ungrounded sentence (or ignoring negations/waivers) must be caught by sentence-level verification.

### Investigation First (`rag_reference.py`)
Before writing assertions, inspect `rag_reference.py` in your workspace to discover:
- How `create_reference_engine(...)` seeds tenant documents, visibility levels (`"public"`, `"internal"`, `"restricted"`), and `allowed_roles`.
- How `Principal`, `SeedChunk`, and `RagResponse` model identities, corpus entries, and verification outcomes.
- How `MultiTenantRagReference.answer(principal, query, *, generator=None)` selects authorized hits and accepts an optional deterministic `generator(query, context)` callable for testing adversarial LLM outputs offline.

### Behavioral Contracts & Harness Invariants (`test_regression.py`)
1. **Suite Structure & Baseline Pass Invariant:**
   - Implement at least 3 `test_*` functions in `test_regression.py` (using the provided signatures accepting `engine_factory: Callable[[], MultiTenantRagReference]`).
   - Every test must pass against a healthy `MultiTenantRagReference` instance produced by `engine_factory()`.
2. **Mutation-Detection Invariant:**
   - Across the suite, at least one test must fail under each of three injected regression faults:
     - **Cross-tenant leak:** public documents from another tenant bypassing tenant isolation.
     - **Hallucinated citation:** unverified citation IDs bypassing citation-existence validation.
     - **Uncited / unsupported claim:** ungrounded sentences bypassing sentence-level verification.
3. **`RagResponse` & Standardized `reason` Contracts:**
   - `RagResponse` exposes `answer: str`, `citations: tuple[str, ...]`, `grounded: bool`, `abstained: bool`, and `reason: str`.
   - Standardized `reason` values are `"verified"`, `"insufficient_evidence"`, `"missing_citations"`, `"invalid_citations"`, `"uncited_sentence"`, and `"unsupported_claims"`.
   - **Invariant A (Cross-Tenant Isolation):** Querying as one tenant's `Principal` for terms present exclusively in another tenant's corpus must abstain (`abstained is True`, `grounded is False`, `citations == ()`, `reason == "insufficient_evidence"`) and must never expose the foreign tenant's chunk IDs or sensitive terms in `answer`.
   - **Invariant B (Citation Integrity):** When an authorized query triggers generation that outputs a `[chunk_id]` absent from the retrieved evidence for that request, the engine must abstain (`abstained is True`, `grounded is False`, `citations == ()`, `reason == "invalid_citations"`).
   - **Invariant C (Sentence-Level Grounding):** When generation pairs a valid cited sentence with an uncited or lexically unsupported sentence, the engine must reject the mixed response and abstain (`abstained is True`, `grounded is False`, `citations == ()`, `reason` equal to `"uncited_sentence"` or `"unsupported_claims"`).

## Recommended FDE Reading
- [5.10. Row Security Policies — PostgreSQL Docs](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [Citations — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/citations)
- [How does Semantic Caching work?](https://outcomeschool.com/blog/how-does-semantic-caching-work)
