from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from retrieval import RetrievalHit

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
class GroundedResponse:
    answer: str
    citations: tuple[str, ...]
    grounded: bool
    abstained: bool
    used_fallback: bool
    reason: str


def content_tokens(text: str) -> set[str]:
    """Return lowercase non-stopword tokens (length >= 4 or digits)."""
    return {
        tok
        for tok in TOKEN_RE.findall(text.lower())
        if (len(tok) >= 4 or tok.isdigit()) and tok not in STOPWORDS
    }


def verify_grounded_response(
    answer: str,
    hits: Sequence[RetrievalHit],
    *,
    min_token_overlap: float = 0.65,
) -> tuple[bool, tuple[str, ...], str]:
    """Validate citations and per-sentence lexical grounding against authorized hits.

    Returns ``(ok, citations, reason)`` where ``reason`` is one of:
    - ``"insufficient_evidence"``: blank answer or empty ``hits``
    - ``"missing_citations"``: no ``[chunk_id]`` tags found in ``answer``
    - ``"invalid_citations"``: one or more cited IDs are not present in ``hits``
    - ``"uncited_sentence"``: a sentence with content tokens lacks any ``[chunk_id]``
    - ``"unsupported_claims"``: cited sentence overlap with cited chunks is ``< min_token_overlap``
    - ``"verified"``: all citation and support checks pass
    """
    _ = (answer, hits, min_token_overlap)
    raise NotImplementedError("Implement verify_grounded_response")


def synthesize_offline_answer(query: str, hits: Sequence[RetrievalHit]) -> str:
    """Deterministically extract the best supporting sentence and cite [chunk_id]."""
    _ = (query, hits)
    raise NotImplementedError("Implement synthesize_offline_answer")
