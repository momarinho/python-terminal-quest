from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset({"the", "and", "for", "with", "that", "this", "from", "are", "was", "not"})


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    doc_id: str
    tenant_id: str
    allowed_roles: tuple[str, ...]
    text: str
    visibility: Literal["tenant", "public"] = "tenant"


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    tenant_id: str
    text: str
    score: int


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS}


class TenantKnowledgeBase:
    """Multi-tenant knowledge index enforcing pre-retrieval ACL isolation."""

    def __init__(self, chunks: list[KnowledgeChunk]) -> None:
        self._chunks = list(chunks)

    def _is_authorized(self, chunk: KnowledgeChunk, *, tenant_id: str, role: str) -> bool:
        tenant_ok = chunk.visibility == "public" or chunk.tenant_id == tenant_id
        role_ok = not chunk.allowed_roles or role in chunk.allowed_roles
        return tenant_ok and role_ok

    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        role: str,
        top_k: int = 3,
    ) -> list[RetrievedChunk]:
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        q_tokens = _tokenize(query)
        authorized = [
            chunk for chunk in self._chunks if self._is_authorized(chunk, tenant_id=tenant_id, role=role)
        ]
        scored: list[RetrievedChunk] = []
        for chunk in authorized:
            overlap = len(q_tokens & _tokenize(chunk.text))
            if overlap > 0:
                scored.append(
                    RetrievedChunk(
                        chunk_id=chunk.chunk_id,
                        doc_id=chunk.doc_id,
                        tenant_id=chunk.tenant_id,
                        text=chunk.text,
                        score=overlap,
                    )
                )
        scored.sort(key=lambda item: (-item.score, item.chunk_id))
        return scored[:top_k]


def verify_citations(
    answer_text: str,
    cited_doc_ids: list[str],
    retrieved_chunks: list[RetrievedChunk],
) -> bool:
    if not cited_doc_ids:
        return False
    by_doc: dict[str, list[str]] = {}
    for chunk in retrieved_chunks:
        by_doc.setdefault(chunk.doc_id, []).append(chunk.text)
    if any(doc_id not in by_doc for doc_id in cited_doc_ids):
        return False
    answer_tokens = _tokenize(answer_text)
    if not answer_tokens:
        return False
    cited_text = " ".join(text for doc_id in cited_doc_ids for text in by_doc[doc_id])
    return bool(answer_tokens & _tokenize(cited_text))
