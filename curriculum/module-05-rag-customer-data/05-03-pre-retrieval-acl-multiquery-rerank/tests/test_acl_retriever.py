from __future__ import annotations

import pytest
from acl_retriever import (
    AclDocumentChunk,
    MultiTenantRetriever,
    Principal,
    is_chunk_authorized,
)


def _chunk(
    chunk_id: str,
    tenant_id: str,
    visibility: str,
    roles: list[str],
    text: str,
    emb: tuple[float, ...],
) -> AclDocumentChunk:
    return AclDocumentChunk(
        chunk_id=chunk_id,
        doc_id=chunk_id.split(":", 1)[0],
        tenant_id=tenant_id,
        visibility=visibility,  # type: ignore[arg-type]
        allowed_roles=frozenset(roles),
        text=text,
        embedding=emb,
    )


class _KeywordReranker:
    def score(self, query: str, text: str) -> float:
        q_words = set(query.lower().split())
        t_words = set(text.lower().split())
        bonus = 10.0 if "not" in t_words and "not" in q_words else 0.0
        return float(len(q_words & t_words)) + bonus


def test_acl_visibility_and_fail_closed_rules() -> None:
    pub_b = _chunk("b-pub:0", "tenant-b", "public", [], "Public B policy.", (1.0, 0.0))
    pub_a = _chunk("a-pub:0", "tenant-a", "public", [], "Public A policy.", (1.0, 0.0))
    int_a = _chunk("a-int:0", "tenant-a", "internal", [], "Internal A handbook.", (1.0, 0.0))
    rest_a = _chunk("a-sec:0", "tenant-a", "restricted", ["secops"], "Restricted key vault.", (1.0, 0.0))
    rest_empty = _chunk("a-broken:0", "tenant-a", "restricted", [], "No roles assigned.", (1.0, 0.0))

    alice_no_role = Principal("tenant-a", frozenset())
    alice_eng = Principal("tenant-a", frozenset({"engineer"}))
    alice_sec = Principal("tenant-a", frozenset({"secops"}))
    blank = Principal("   ", frozenset({"secops"}))

    assert is_chunk_authorized(pub_b, alice_sec) is False
    assert is_chunk_authorized(pub_a, alice_no_role) is True
    assert is_chunk_authorized(int_a, alice_no_role) is False
    assert is_chunk_authorized(int_a, alice_eng) is True
    assert is_chunk_authorized(rest_a, alice_eng) is False
    assert is_chunk_authorized(rest_a, alice_sec) is True
    assert is_chunk_authorized(rest_empty, alice_sec) is False
    assert is_chunk_authorized(pub_a, blank) is False


def test_pre_retrieval_acl_prevents_starvation_and_idf_leakage() -> None:
    baseline = MultiTenantRetriever()
    baseline.add_chunks(
        [
            _chunk("a-1:0", "tenant-a", "public", [], "Rotate tenant_key every 90 days.", (0.9, 0.1)),
            _chunk("a-2:0", "tenant-a", "internal", ["eng"], "Audit logs record rotation events.", (0.4, 0.6)),
        ]
    )

    shared = MultiTenantRetriever()
    shared.add_chunks(
        [
            _chunk("a-1:0", "tenant-a", "public", [], "Rotate tenant_key every 90 days.", (0.9, 0.1)),
            _chunk("a-2:0", "tenant-a", "internal", ["eng"], "Audit logs record rotation events.", (0.4, 0.6)),
        ]
    )
    shared.add_chunks(
        [
            _chunk(
                f"b-{i}:0",
                "tenant-b",
                "public",
                [],
                "tenant_key tenant_key tenant_key secret policy.",
                (1.0, 0.0),
            )
            for i in range(15)
        ]
    )

    alice = Principal("tenant-a", frozenset({"eng"}))
    base_res = baseline.search(alice, "tenant_key rotation", (1.0, 0.0), top_k=2)
    shared_res = shared.search(alice, "tenant_key rotation", (1.0, 0.0), top_k=2)

    assert [r.chunk.chunk_id for r in shared_res] == ["a-1:0", "a-2:0"]
    assert [r.bm25_score for r in shared_res] == pytest.approx([r.bm25_score for r in base_res])
    assert [r.rrf_score for r in shared_res] == pytest.approx([r.rrf_score for r in base_res])

    ctx = shared.build_context_window(shared_res, max_chars=200)
    assert "[a-1:0]" in ctx
    assert "tenant-b" not in ctx
    assert "b-0:0" not in ctx


def test_multi_query_search_and_reranker_stay_tenant_isolated() -> None:
    retriever = MultiTenantRetriever(rrf_k=60)
    retriever.add_chunks(
        [
            _chunk("a-cov:0", "tenant-a", "public", [], "Standard plan covers laptop repair.", (0.9, 0.1)),
            _chunk("a-exc:0", "tenant-a", "public", [], "Liquid damage is not covered under standard plan.", (0.2, 0.8)),
            _chunk("b-sec:0", "tenant-b", "public", [], "not covered exception secret for tenant b.", (0.99, 0.99)),
        ]
    )
    alice = Principal("tenant-a")
    variants = [
        ("standard plan coverage", (0.95, 0.05)),
        ("liquid damage not covered", (0.15, 0.85)),
    ]
    fused = retriever.multi_query_search(alice, variants, per_query_k=2, top_k=5)
    assert all(r.chunk.tenant_id == "tenant-a" for r in fused)
    assert {r.chunk.chunk_id for r in fused} == {"a-cov:0", "a-exc:0"}

    reranked = retriever.rerank("is liquid damage not covered", fused, _KeywordReranker(), top_k=1)
    assert len(reranked) == 1
    assert reranked[0].chunk.chunk_id == "a-exc:0"
    assert reranked[0].rerank_score is not None and reranked[0].rerank_score > 10.0

    with pytest.raises(ValueError):
        retriever.multi_query_search(alice, [], top_k=1)
    with pytest.raises(ValueError):
        retriever.rerank("q", fused, _KeywordReranker(), top_k=0)


def test_search_validation_and_empty_authorized_set() -> None:
    retriever = MultiTenantRetriever()
    retriever.add_chunks(
        [_chunk("b-1:0", "tenant-b", "restricted", ["admin"], "Secret B.", (1.0, 0.0))]
    )
    assert retriever.search(Principal("tenant-a"), "Secret", (1.0, 0.0)) == []

    with pytest.raises(ValueError):
        retriever.search(Principal(""), "Secret", (1.0, 0.0))
    with pytest.raises(ValueError):
        retriever.search(Principal("tenant-a"), "Secret", (1.0,))
    with pytest.raises(ValueError):
        retriever.build_context_window([], max_chars=0)


def test_add_chunks_is_atomic_and_rrf_rules_are_deterministic() -> None:
    retriever = MultiTenantRetriever(rrf_k=60)
    with pytest.raises(ValueError):
        retriever.add_chunks(
            [
                _chunk("a-1:0", "tenant-a", "public", [], "Rotate keys.", (1.0, 0.0)),
                _chunk("a-2:0", "tenant-a", "public", [], "Bad dim.", (1.0,)),
            ]
        )
    alice = Principal("tenant-a")
    assert retriever.authorized_chunks(alice) == []

    retriever.add_chunks(
        [
            _chunk("a-z:0", "tenant-a", "public", [], "rotate keys", (0.0, 1.0, 0.0)),
            _chunk("a-a:0", "tenant-a", "public", [], "other text", (0.0, 1.0, 0.0)),
        ]
    )
    single_q = retriever.search(alice, "rotate", (1.0, 0.0, 0.0), top_k=2)
    dup_q = retriever.search(alice, "rotate rotate rotate", (1.0, 0.0, 0.0), top_k=2)
    assert [r.bm25_score for r in dup_q] == pytest.approx([r.bm25_score for r in single_q])
    assert single_q[0].chunk.chunk_id == "a-z:0"
    assert single_q[0].rrf_score == pytest.approx(1.0 / 61.0 + 1.0 / 62.0)
    assert single_q[1].chunk.chunk_id == "a-a:0"
    assert single_q[1].bm25_score == 0.0
    assert single_q[1].rrf_score == pytest.approx(1.0 / 61.0)
