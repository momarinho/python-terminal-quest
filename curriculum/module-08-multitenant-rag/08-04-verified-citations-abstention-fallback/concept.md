## Verified Citations, Lexical Grounding & Safe Abstention

Even with pre-retrieval ACL isolation, an LLM can still hallucinate: it may invent `[doc-99:0]`, emit an uncited claim, or blend unsupported numbers into a cited sentence.

### FDE Production Framing & Failure Modes
- **Why groundedness + abstention defines customer trust:** In enterprise RAG, customers judge reliability on the edge cases where evidence is missing, weak, or nuanced—not the easy happy path. If retrieval returns low-scoring chunks or misses a qualifying clause, an unverified generator will extrapolate rather than admit ignorance.
- **Negation, exception & multi-aspect failure modes:** Both BM25 and bi-encoder embeddings struggle with negations (`"not covered"`) and split rules (coverage in Chapter 3 vs. waiting-period exceptions in Chapter 5), while conversational queries (`"And what about Basic?"`) or multi-part comparisons (`"compare A and B"`) can leave Stage-1 retrieval with partial evidence unless standalone query rewriting or Multi-Query RRF is paired with reranking. Note also that lexical token-overlap gating is a fast deterministic circuit breaker—it catches fabricated claims and invented numbers, but cannot alone detect subtle negation flips (`"is rotated"` vs. `"is not rotated"`) or pure synonym paraphrases, which require NLI/LLM-judge evals and dedicated negation regression tests (`08-06`).
- **Last-line verification gate:** Post-generation citation verification (`[doc_id:idx]` existence) and per-sentence lexical grounding act as a deterministic circuit breaker: if any factual sentence lacks direct token support or cites a non-existent chunk, the engine **abstains** (`ABSTENTION_TEXT`) instead of shipping an unverified answer. Benchmark retrieval recall and abstention behavior on `>=20` real user questions per document archetype (explicitly including unanswerable and negation queries) before adjusting thresholds.

### Behavioral Contracts & Invariants (`grounded_verifier.py`)
- **`ABSTENTION_TEXT`**, **`CITATION_RE`**, **`SENTENCE_SPLIT_RE`**, **`TOKEN_RE`**, and **`STOPWORDS`** are provided in `grounded_verifier.py`.
- **`EvidenceChunk`:** Frozen dataclass with `chunk_id: str`, `text: str`, and `score: float = 1.0`.
- **`GroundingReport`:** Frozen dataclass with `grounded: bool`, `abstained: bool`, `answer: str`, `cited_chunk_ids: tuple[str, ...]`, `invalid_citations: tuple[str, ...]`, `unsupported_sentences: tuple[str, ...]`, and `reason: str`.

#### Extraction & Tokenization Contracts
1. **`extract_citations(answer: str) -> list[str]`:** Return unique chunk IDs captured by `CITATION_RE` (`[doc_id:idx]`) in order of first appearance.
2. **`content_tokens(text: str) -> set[str]`:** Extract lowercase tokens matching `TOKEN_RE`, retaining only tokens not in `STOPWORDS` that either have length `>= 4` or consist solely of digits (so hallucinated numbers like `30` or `9999` remain verifiable).

#### Grounding Verification Contract (`verify_grounded_answer`)
Signature: `verify_grounded_answer(answer, evidence, *, min_token_overlap=0.65, min_evidence_score=0.0, abstention_text=ABSTENTION_TEXT) -> GroundingReport`

- **Parameter invariant:** Raise `ValueError` if `min_token_overlap` is outside `[0.0, 1.0]`.
- **Fail-closed abstention invariant:** Any failed gate returns `GroundingReport` with `grounded=False`, `abstained=True`, and `answer=abstention_text`. Checks execute in strict priority order so the earliest gate determines `reason`:
  1. **`"insufficient_evidence"`:** Triggered when `answer` is blank after stripping, `evidence` is empty, or every `chunk.score < min_evidence_score`. Leaves `cited_chunk_ids`, `invalid_citations`, and `unsupported_sentences` empty.
  2. **`"missing_citations"`:** Triggered when no `[chunk_id]` tags appear anywhere in `answer`. Leaves `cited_chunk_ids`, `invalid_citations`, and `unsupported_sentences` empty.
  3. **`"invalid_citations"`:** Triggered when one or more cited chunk IDs are absent from `evidence`. Populates `cited_chunk_ids` with the valid cited IDs and `invalid_citations` with the unknown cited IDs in citation order; `unsupported_sentences` remains empty.
  4. **Per-sentence support (`"uncited_sentence"` / `"unsupported_claims"`):**
     - Split the trimmed answer into non-blank sentences using `SENTENCE_SPLIT_RE`.
     - *Anti-inflation invariant:* Strip all `[...]` citation tags (`CITATION_RE`) from each sentence **before** computing `content_tokens` for the claim—so a chunk ID itself never inflates token overlap. Sentences whose stripped prose contains zero `content_tokens` require no citation check.
     - For every sentence with non-empty claim tokens:
       - If the sentence contains no `[chunk_id]` citation, record it in `unsupported_sentences` as `"uncited_sentence"`.
       - Otherwise compute the lexical support ratio `|claim_tokens ∩ support_tokens| / |claim_tokens|`, where `support_tokens` is the union of `content_tokens` across the evidence chunks cited in **that** sentence. If the ratio is `< min_token_overlap`, record the sentence in `unsupported_sentences` as `"unsupported_claims"`.
     - If `unsupported_sentences` is non-empty, abstain with `cited_chunk_ids` set to the valid cited IDs, `invalid_citations=()`, `unsupported_sentences` holding all failing sentences, and `reason` equal to the failure code of the **first** failing sentence (`"uncited_sentence"` or `"unsupported_claims"`).
- **Verified outcome:** If all checks pass, return `GroundingReport(grounded=True, abstained=False, answer=answer.strip(), cited_chunk_ids=tuple(cited), invalid_citations=(), unsupported_sentences=(), reason="verified")`.

## Recommended FDE Reading
- [Citations — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/citations)
- [How do Query Rewriting and Multi-Query Retrieval work?](https://outcomeschool.com/blog/how-do-query-rewriting-and-multi-query-retrieval-work)
