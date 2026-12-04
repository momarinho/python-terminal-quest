from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

ABSTENTION_TEXT = (
    "Insufficient verified evidence in authorized documents to answer this question."
)
CITATION_RE = re.compile(r"\[([a-zA-Z0-9_.:-]+)\]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
TOKEN_RE = re.compile(r"[a-z0-9_]+")
STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "after",
        "also",
        "been",
        "before",
        "between",
        "could",
        "does",
        "from",
        "have",
        "into",
        "more",
        "must",
        "only",
        "other",
        "over",
        "should",
        "some",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "using",
        "very",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "would",
    }
)


@dataclass(frozen=True)
class EvidenceChunk:
    chunk_id: str
    text: str
    score: float = 1.0


@dataclass(frozen=True)
class GroundingReport:
    grounded: bool
    abstained: bool
    answer: str
    cited_chunk_ids: tuple[str, ...]
    invalid_citations: tuple[str, ...]
    unsupported_sentences: tuple[str, ...]
    reason: str


def extract_citations(answer: str) -> list[str]:
    """Return unique cited chunk IDs in order of first appearance."""
    return list(dict.fromkeys(CITATION_RE.findall(answer)))


def content_tokens(text: str) -> set[str]:
    """Return lowercase non-stopword tokens (length >= 4 or digits)."""
    return {
        tok
        for tok in TOKEN_RE.findall(text.lower())
        if (len(tok) >= 4 or tok.isdigit()) and tok not in STOPWORDS
    }


def verify_grounded_answer(
    answer: str,
    evidence: Sequence[EvidenceChunk],
    *,
    min_token_overlap: float = 0.65,
    min_evidence_score: float = 0.0,
    abstention_text: str = ABSTENTION_TEXT,
) -> GroundingReport:
    """Verify inline citations and per-sentence lexical grounding, abstaining on failure."""
    if not 0.0 <= min_token_overlap <= 1.0:
        raise ValueError("min_token_overlap must be between 0.0 and 1.0")

    cleaned_answer = answer.strip()
    if (
        not cleaned_answer
        or not evidence
        or all(chunk.score < min_evidence_score for chunk in evidence)
    ):
        return GroundingReport(
            grounded=False,
            abstained=True,
            answer=abstention_text,
            cited_chunk_ids=(),
            invalid_citations=(),
            unsupported_sentences=(),
            reason="insufficient_evidence",
        )

    evidence_by_id = {chunk.chunk_id: chunk for chunk in evidence}
    cited = extract_citations(cleaned_answer)
    if not cited:
        return GroundingReport(
            grounded=False,
            abstained=True,
            answer=abstention_text,
            cited_chunk_ids=(),
            invalid_citations=(),
            unsupported_sentences=(),
            reason="missing_citations",
        )

    valid_cited = tuple(cid for cid in cited if cid in evidence_by_id)
    invalid_cited = tuple(cid for cid in cited if cid not in evidence_by_id)
    if invalid_cited:
        return GroundingReport(
            grounded=False,
            abstained=True,
            answer=abstention_text,
            cited_chunk_ids=valid_cited,
            invalid_citations=invalid_cited,
            unsupported_sentences=(),
            reason="invalid_citations",
        )

    sentences = [
        part.strip()
        for part in SENTENCE_SPLIT_RE.split(cleaned_answer)
        if part.strip()
    ]
    unsupported: list[str] = []
    first_reason: str | None = None
    for sentence in sentences:
        sent_cids = extract_citations(sentence)
        prose = CITATION_RE.sub(" ", sentence)
        claim_tokens = content_tokens(prose)
        if not claim_tokens:
            continue
        if not sent_cids:
            unsupported.append(sentence)
            if first_reason is None:
                first_reason = "uncited_sentence"
            continue
        support_tokens: set[str] = set()
        for cid in sent_cids:
            support_tokens |= content_tokens(evidence_by_id[cid].text)
        overlap = len(claim_tokens & support_tokens) / len(claim_tokens)
        if overlap < min_token_overlap:
            unsupported.append(sentence)
            if first_reason is None:
                first_reason = "unsupported_claims"

    if unsupported:
        return GroundingReport(
            grounded=False,
            abstained=True,
            answer=abstention_text,
            cited_chunk_ids=valid_cited,
            invalid_citations=(),
            unsupported_sentences=tuple(unsupported),
            reason=first_reason or "unsupported_claims",
        )

    return GroundingReport(
        grounded=True,
        abstained=False,
        answer=cleaned_answer,
        cited_chunk_ids=valid_cited,
        invalid_citations=(),
        unsupported_sentences=(),
        reason="verified",
    )
