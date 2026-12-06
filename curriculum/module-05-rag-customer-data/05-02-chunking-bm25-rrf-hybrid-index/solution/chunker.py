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
    normalized = " ".join(text.split())
    if not normalized:
        return []
    return [part.strip() for part in SENTENCE_SPLIT_RE.split(normalized) if part.strip()]


def chunk_document(
    doc_id: str,
    text: str,
    *,
    max_chars: int = 280,
    overlap_sentences: int = 1,
    context_prefix: str = "",
) -> list[TextChunk]:
    """Pack complete sentences into overlapping chunks with deterministic doc_id:idx IDs."""
    clean_doc_id = doc_id.strip()
    if not clean_doc_id:
        raise ValueError("doc_id must be non-empty")
    if max_chars <= 0:
        raise ValueError("max_chars must be > 0")
    if overlap_sentences < 0:
        raise ValueError("overlap_sentences must be >= 0")

    sentences = split_sentences(text)
    if not sentences:
        return []

    prefix = context_prefix.strip()
    chunks: list[TextChunk] = []
    cursor = 0
    idx = 0

    while cursor < len(sentences):
        current: list[str] = [sentences[cursor]]
        char_len = len(current[0])
        next_pos = cursor + 1

        while next_pos < len(sentences):
            candidate = sentences[next_pos]
            projected_len = char_len + 1 + len(candidate)
            if projected_len > max_chars:
                break
            current.append(candidate)
            char_len = projected_len
            next_pos += 1

        body = " ".join(current)
        full_text = f"{prefix}\n{body}" if prefix else body
        chunks.append(
            TextChunk(
                chunk_id=f"{clean_doc_id}:{idx}",
                doc_id=clean_doc_id,
                index=idx,
                text=full_text,
                context_prefix=prefix,
            )
        )
        idx += 1
        if next_pos >= len(sentences):
            break
        step = max(1, len(current) - overlap_sentences)
        cursor += step

    return chunks
