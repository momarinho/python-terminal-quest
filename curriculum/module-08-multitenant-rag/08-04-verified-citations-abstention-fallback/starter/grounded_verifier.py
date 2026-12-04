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
    _ = answer
    raise NotImplementedError("Implement extract_citations")


def content_tokens(text: str) -> set[str]:
    """Return lowercase non-stopword tokens (length >= 4 or digits)."""
    _ = text
    raise NotImplementedError("Implement content_tokens")


def verify_grounded_answer(
    answer: str,
    evidence: Sequence[EvidenceChunk],
    *,
    min_token_overlap: float = 0.65,
    min_evidence_score: float = 0.0,
    abstention_text: str = ABSTENTION_TEXT,
) -> GroundingReport:
    """Verify inline citations and per-sentence lexical grounding, abstaining on failure.

    Standardized ``GroundingReport.reason`` codes:
    - ``"insufficient_evidence"``: blank answer, empty evidence, or all scores ``< min_evidence_score``
    - ``"missing_citations"``: no ``[chunk_id]`` tags found in ``answer``
    - ``"invalid_citations"``: one or more cited IDs are not present in ``evidence``
    - ``"uncited_sentence"``: first failing sentence with content tokens lacks any ``[chunk_id]``
    - ``"unsupported_claims"``: first failing cited sentence has overlap ``< min_token_overlap``
    - ``"verified"``: all citation and support checks pass
    """
    _ = (answer, evidence, min_token_overlap, min_evidence_score, abstention_text)
    raise NotImplementedError("Implement verify_grounded_answer")
