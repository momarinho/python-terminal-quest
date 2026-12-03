## Verified Citations, Lexical Grounding & Safe Abstention

Even with pre-retrieval ACL isolation, an LLM can still hallucinate: it may invent `[doc-99:0]`, emit an uncited claim, or blend unsupported numbers into a cited sentence.

### Exact Contracts (`grounded_verifier.py`)
- **`ABSTENTION_TEXT`**, **`CITATION_RE`**, **`SENTENCE_SPLIT_RE`**, and **`STOPWORDS`** are provided in `grounded_verifier.py`.
- **`EvidenceChunk`:** Frozen dataclass with `chunk_id: str`, `text: str`, and `score: float = 1.0`.
- **`GroundingReport`:** Frozen dataclass with:
  - `grounded: bool`, `abstained: bool`, `answer: str`
  - `cited_chunk_ids: tuple[str, ...]`
  - `invalid_citations: tuple[str, ...]`
  - `unsupported_sentences: tuple[str, ...]`
  - `reason: str`

#### Verification Rules
1. **`extract_citations(answer: str) -> list[str]`:** Return unique bracketed chunk IDs matching `CITATION_RE` (`[doc_id:idx]`) in order of first appearance.
2. **`content_tokens(text: str) -> set[str]`:** Extract lowercase `[a-z0-9_]+` tokens where `(len(tok) >= 4 or tok.isdigit())` and `tok not in STOPWORDS`.
3. **`verify_grounded_answer(answer, evidence, *, min_token_overlap=0.65, min_evidence_score=0.0, abstention_text=ABSTENTION_TEXT) -> GroundingReport`:**
   - Validate `0.0 <= min_token_overlap <= 1.0` (`ValueError`).
   - Abstain (`grounded=False`, `abstained=True`, `answer=abstention_text`) when:
     - `answer` is blank, `evidence` is empty, or every `chunk.score < min_evidence_score` (`reason="insufficient_evidence"`).
     - No citations appear in `answer` (`reason="missing_citations"`).
     - Any cited ID is absent from `evidence` (`invalid_citations` populated, `reason="invalid_citations"`).
     - Any sentence with non-empty `content_tokens` (computed **after stripping `[...]` citation tags**) either has no citation in that sentence OR has `len(claim_tokens & support_tokens) / len(claim_tokens) < min_token_overlap` against the union of `content_tokens` of the chunks cited in that sentence (`unsupported_sentences` populated, `reason="unsupported_claims"`).
   - If all checks pass, return `GroundingReport(grounded=True, abstained=False, answer=answer.strip(), cited_chunk_ids=tuple(cited), invalid_citations=(), unsupported_sentences=(), reason="verified")`.
