from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocChunk:
    chunk_id: str
    doc_id: str
    text: str


def chunk_document(
    doc_id: str,
    text: str,
    max_chars: int = 200,
    overlap_sentences: int = 1,
) -> list[DocChunk]:
    """Split text into sentence-aligned overlapping chunks with 0-indexed `chunk_id = f'{doc_id}:{idx}'`."""
    # TODO: Split via re.split(r'(?<=[.!?])\s+', text.strip()), pack <= max_chars, advance by max(1, count - overlap_sentences)
    raise NotImplementedError("TODO: chunk_document")
