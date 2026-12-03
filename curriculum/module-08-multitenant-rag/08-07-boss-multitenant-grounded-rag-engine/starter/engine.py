from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from grounding import GroundedResponse
from retrieval import MultiTenantHybridIndex, Principal


class LlmGenerator(Protocol):
    def generate(self, *, query: str, context: str, tenant_id: str) -> str: ...


@dataclass(frozen=True)
class AuditEvent:
    tenant_id: str
    query: str
    retrieved_chunk_ids: tuple[str, ...]
    cited_chunk_ids: tuple[str, ...]
    grounded: bool
    abstained: bool
    used_fallback: bool
    reason: str


class MultiTenantRagEngine:
    """End-to-end multi-tenant grounded RAG engine with offline fallback and audit log."""

    def __init__(
        self,
        index: MultiTenantHybridIndex,
        *,
        llm_client: LlmGenerator | None = None,
        min_token_overlap: float = 0.65,
        min_vector_score_when_no_lexical: float = 0.15,
    ) -> None:
        self.index = index
        self.llm_client = llm_client
        self.min_token_overlap = min_token_overlap
        self.min_vector_score_when_no_lexical = min_vector_score_when_no_lexical
        self.audit_log: list[AuditEvent] = []

    def answer(
        self,
        principal: Principal,
        query: str,
        *,
        top_k: int = 4,
    ) -> GroundedResponse:
        """Retrieve tenant-isolated evidence, verify citations, and abstain or fall back safely.

        Exact ``GroundedResponse.reason`` values:
        - ``"insufficient_evidence"``: empty hits or weak non-lexical top hit (abstained).
        - ``"verified"``: ``llm_client`` response passed ``verify_grounded_response``.
        - ``"missing_citations"`` / ``"invalid_citations"`` / ``"uncited_sentence"`` /
          ``"unsupported_claims"``: verifier failure reason propagated on abstention.
        - ``"offline_fallback"``: ``llm_client.generate`` raised and verified offline synthesis succeeded.
        - ``"offline_extractive"``: ``llm_client`` was ``None`` and verified offline synthesis succeeded.
        """
        _ = (principal, query, top_k)
        raise NotImplementedError("Implement MultiTenantRagEngine.answer")
