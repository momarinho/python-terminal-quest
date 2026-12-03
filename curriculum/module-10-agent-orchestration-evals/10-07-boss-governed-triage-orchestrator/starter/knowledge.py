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


class TenantKnowledgeBase:
    """Multi-tenant knowledge index enforcing pre-retrieval ACL isolation."""

    def __init__(self, chunks: list[KnowledgeChunk]) -> None:
        self._chunks = list(chunks)

    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        role: str,
        top_k: int = 3,
    ) -> list[RetrievedChunk]:
        # TODO: Filter by visibility/tenant_id and allowed_roles BEFORE scoring, then rank.
        raise NotImplementedError("TODO: TenantKnowledgeBase.search")


def verify_citations(
    answer_text: str,
    cited_doc_ids: list[str],
    retrieved_chunks: list[RetrievedChunk],
) -> bool:
    # TODO: Ensure non-empty valid doc citations with lexical grounding in cited chunks.
    raise NotImplementedError("TODO: verify_citations")
