from __future__ import annotations

import re
from dataclasses import dataclass

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class TextChunk:
    chunk_id: str
    doc_id: str
    index: int
    text: str
    context_prefix: str = ""


def split_sentences(text: str) -> list[str]:
    """Normalize whitespace and split text on deterministic sentence boundaries."""
    _ = text
    raise NotImplementedError("Implement split_sentences")


def chunk_document(
    doc_id: str,
    text: str,
    *,
    max_chars: int = 280,
    overlap_sentences: int = 1,
    context_prefix: str = "",
) -> list[TextChunk]:
    """Pack complete sentences into overlapping chunks with deterministic doc_id:idx IDs."""
    _ = (doc_id, text, max_chars, overlap_sentences, context_prefix)
    raise NotImplementedError("Implement chunk_document")
