from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from chunking import split_sentences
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
    """Validate citations and per-sentence lexical grounding against authorized hits."""
    if not 0.0 <= min_token_overlap <= 1.0:
        raise ValueError("min_token_overlap must be between 0.0 and 1.0")
    cleaned = answer.strip()
    if not cleaned or not hits:
        return (False, (), "insufficient_evidence")

    hits_by_id = {hit.chunk.chunk_id: hit for hit in hits}
    cited = list(dict.fromkeys(CITATION_RE.findall(cleaned)))
    if not cited:
        return (False, (), "missing_citations")
    if any(cid not in hits_by_id for cid in cited):
        return (False, (), "invalid_citations")

    for sentence in SENTENCE_SPLIT_RE.split(cleaned):
        part = sentence.strip()
        if not part:
            continue
        sent_cids = CITATION_RE.findall(part)
        prose = CITATION_RE.sub(" ", part)
        claim_tokens = content_tokens(prose)
        if not claim_tokens:
            continue
        if not sent_cids:
            return (False, (), "uncited_sentence")
        support: set[str] = set()
        for cid in sent_cids:
            support |= content_tokens(hits_by_id[cid].chunk.text)
        if len(claim_tokens & support) / len(claim_tokens) < min_token_overlap:
            return (False, (), "unsupported_claims")

    return (True, tuple(cited), "verified")


def synthesize_offline_answer(query: str, hits: Sequence[RetrievalHit]) -> str:
    """Deterministically extract the best supporting sentence and cite [chunk_id]."""
    if not hits:
        return ABSTENTION_TEXT
    q_tokens = content_tokens(query)
    best_score = -1
    best_sentence = ""
    best_cid = hits[0].chunk.chunk_id

    for hit in hits:
        text = hit.chunk.text
        prefix = hit.chunk.context_prefix
        if prefix and text.startswith(f"{prefix}\n"):
            text = text[len(prefix) + 1 :]
        for sentence in split_sentences(text):
            overlap = len(q_tokens & content_tokens(sentence))
            if overlap > best_score:
                best_score = overlap
                best_sentence = sentence
                best_cid = hit.chunk.chunk_id

    if not best_sentence:
        best_sentence = hits[0].chunk.text.splitlines()[-1].strip()
    punct = best_sentence[-1] if best_sentence and best_sentence[-1] in ".!?" else "."
    body = best_sentence[:-1] if best_sentence and best_sentence[-1] in ".!?" else best_sentence
    return f"{body} [{best_cid}]{punct}"
