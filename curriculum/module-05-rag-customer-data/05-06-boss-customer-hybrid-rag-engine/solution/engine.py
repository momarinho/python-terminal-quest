from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from grounding import (
    ABSTENTION_TEXT,
    GroundedResponse,
    synthesize_offline_answer,
    verify_grounded_response,
)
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

    def _record(self, tenant_id: str, query: str, retrieved: tuple[str, ...], resp: GroundedResponse) -> GroundedResponse:
        self.audit_log.append(
            AuditEvent(
                tenant_id=tenant_id,
                query=query,
                retrieved_chunk_ids=retrieved,
                cited_chunk_ids=resp.citations,
                grounded=resp.grounded,
                abstained=resp.abstained,
                used_fallback=resp.used_fallback,
                reason=resp.reason,
            )
        )
        return resp

    def answer(
        self,
        principal: Principal,
        query: str,
        *,
        top_k: int = 4,
    ) -> GroundedResponse:
        """Retrieve tenant-isolated evidence, verify citations, and abstain or fall back safely."""
        if not principal.tenant_id.strip():
            raise ValueError("principal.tenant_id must be non-empty")
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("query must be non-empty")

        hits = self.index.search(principal, clean_query, top_k=top_k)
        retrieved_ids = tuple(hit.chunk.chunk_id for hit in hits)

        if not hits or (
            hits[0].bm25_score <= 0.0
            and hits[0].vector_score < self.min_vector_score_when_no_lexical
        ):
            return self._record(
                principal.tenant_id,
                clean_query,
                retrieved_ids,
                GroundedResponse(
                    answer=ABSTENTION_TEXT,
                    citations=(),
                    grounded=False,
                    abstained=True,
                    used_fallback=False,
                    reason="insufficient_evidence",
                ),
            )

        context = "\n\n".join(f"[{hit.chunk.chunk_id}] {hit.chunk.text}" for hit in hits)
        llm_failed = False

        if self.llm_client is not None:
            try:
                raw_answer = self.llm_client.generate(
                    query=clean_query,
                    context=context,
                    tenant_id=principal.tenant_id,
                )
            except Exception:
                llm_failed = True
            else:
                ok, cids, reason = verify_grounded_response(
                    raw_answer,
                    hits,
                    min_token_overlap=self.min_token_overlap,
                )
                if not ok:
                    return self._record(
                        principal.tenant_id,
                        clean_query,
                        retrieved_ids,
                        GroundedResponse(
                            answer=ABSTENTION_TEXT,
                            citations=(),
                            grounded=False,
                            abstained=True,
                            used_fallback=False,
                            reason=reason,
                        ),
                    )
                return self._record(
                    principal.tenant_id,
                    clean_query,
                    retrieved_ids,
                    GroundedResponse(
                        answer=raw_answer.strip(),
                        citations=cids,
                        grounded=True,
                        abstained=False,
                        used_fallback=False,
                        reason="verified",
                    ),
                )

        offline_answer = synthesize_offline_answer(clean_query, hits)
        ok, cids, reason = verify_grounded_response(
            offline_answer,
            hits,
            min_token_overlap=self.min_token_overlap,
        )
        if not ok:
            return self._record(
                principal.tenant_id,
                clean_query,
                retrieved_ids,
                GroundedResponse(
                    answer=ABSTENTION_TEXT,
                    citations=(),
                    grounded=False,
                    abstained=True,
                    used_fallback=True,
                    reason=reason,
                ),
            )
        return self._record(
            principal.tenant_id,
            clean_query,
            retrieved_ids,
            GroundedResponse(
                answer=offline_answer,
                citations=cids,
                grounded=True,
                abstained=False,
                used_fallback=True,
                reason="offline_fallback" if llm_failed else "offline_extractive",
            ),
        )
