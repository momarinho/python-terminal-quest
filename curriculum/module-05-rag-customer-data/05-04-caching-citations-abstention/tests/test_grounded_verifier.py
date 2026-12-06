from __future__ import annotations

import pytest
from grounded_verifier import (
    ABSTENTION_TEXT,
    EvidenceChunk,
    content_tokens,
    extract_citations,
    verify_grounded_answer,
)
from rag_cache import EmbeddingCache, SemanticCache


class _CountingEmbedder:
    def __init__(self) -> None:
        self.calls = 0

    def embed(self, text: str) -> tuple[float, ...]:
        self.calls += 1
        return (float(len(text.split())), 1.0)


def test_extract_citations_and_content_tokens() -> None:
    assert extract_citations("Rotate keys [sec:0] and log events [audit:1] [sec:0].") == [
        "sec:0",
        "audit:1",
    ]
    tokens = content_tokens("Keys rotate after 90 days in this policy.")
    assert {"keys", "rotate", "90", "days", "policy"} <= tokens
    assert "after" not in tokens
    assert "this" not in tokens


def test_grounded_answer_passes_when_cited_and_supported() -> None:
    evidence = [
        EvidenceChunk("sec:0", "Tenant API keys rotate every 90 days with dual-token grace."),
        EvidenceChunk("audit:0", "Audit trail logs every key rotation event in PostgreSQL."),
    ]
    answer = (
        "Tenant API keys rotate every 90 days with dual-token grace [sec:0]. "
        "Audit trail logs every rotation event in PostgreSQL [audit:0]."
    )
    report = verify_grounded_answer(answer, evidence)
    assert report.grounded is True
    assert report.abstained is False
    assert report.answer == answer
    assert report.cited_chunk_ids == ("sec:0", "audit:0")
    assert report.invalid_citations == ()
    assert report.unsupported_sentences == ()
    assert report.reason == "verified"


def test_rejects_fabricated_or_missing_citations_and_low_score() -> None:
    evidence = [EvidenceChunk("sec:0", "Tenant API keys rotate every 90 days.", score=0.4)]

    no_cite = verify_grounded_answer("Tenant API keys rotate every 90 days.", evidence)
    assert no_cite.grounded is False
    assert no_cite.abstained is True
    assert no_cite.answer == ABSTENTION_TEXT
    assert no_cite.reason == "missing_citations"

    fake_cite = verify_grounded_answer("Tenant API keys rotate every 90 days [fake:99].", evidence)
    assert fake_cite.grounded is False
    assert fake_cite.abstained is True
    assert fake_cite.invalid_citations == ("fake:99",)
    assert fake_cite.reason == "invalid_citations"

    low_score = verify_grounded_answer(
        "Tenant API keys rotate every 90 days [sec:0].",
        evidence,
        min_evidence_score=0.8,
    )
    assert low_score.abstained is True
    assert low_score.reason == "insufficient_evidence"


def test_rejects_uncited_or_hallucinated_sentence_claims() -> None:
    evidence = [EvidenceChunk("sec:0", "Rate limit allows 60 requests per minute.")]

    mixed = (
        "Rate limit allows 60 requests per minute [sec:0]. "
        "Enterprise accounts bypass rate limits on weekends."
    )
    report_uncited = verify_grounded_answer(mixed, evidence)
    assert report_uncited.grounded is False
    assert report_uncited.abstained is True
    assert len(report_uncited.unsupported_sentences) == 1
    assert report_uncited.reason == "uncited_sentence"

    hallucinated = "Rate limit allows 9999 requests per second without throttling [sec:0]."
    report_hallucinated = verify_grounded_answer(hallucinated, evidence)
    assert report_hallucinated.grounded is False
    assert report_hallucinated.abstained is True
    assert report_hallucinated.reason == "unsupported_claims"

    with pytest.raises(ValueError):
        verify_grounded_answer("hello [sec:0]", evidence, min_token_overlap=1.5)


def test_embedding_cache_and_tenant_partitioned_semantic_cache() -> None:
    embedder = _CountingEmbedder()
    emb_cache = EmbeddingCache(embedder)

    v1 = emb_cache.get_or_embed("  Rotate   API keys  ")
    v2 = emb_cache.get_or_embed("Rotate API keys")
    assert v1 == v2
    assert embedder.calls == 1
    assert emb_cache.misses == 1
    assert emb_cache.hits == 1

    with pytest.raises(ValueError):
        emb_cache.get_or_embed("   ")

    evidence = [EvidenceChunk("sec:0", "Rotate API keys every 90 days.")]
    verified = verify_grounded_answer("Rotate API keys every 90 days [sec:0].", evidence)
    abstained = verify_grounded_answer("No citation here.", evidence)

    sem_cache = SemanticCache(similarity_threshold=0.90)
    sem_cache.store("tenant-a", frozenset({"secops"}), "key rotation", (1.0, 0.0), verified)
    sem_cache.store("tenant-a", frozenset({"secops"}), "bad query", (0.0, 1.0), abstained)

    # Same tenant + same roles + high cosine -> hit
    hit = sem_cache.lookup("tenant-a", frozenset({"secops"}), (0.99, 0.05))
    assert hit is not None and hit.answer == verified.answer

    # Different tenant or different roles -> miss (zero cross-tenant/role leakage)
    assert sem_cache.lookup("tenant-b", frozenset({"secops"}), (1.0, 0.0)) is None
    assert sem_cache.lookup("tenant-a", frozenset({"viewer"}), (1.0, 0.0)) is None
    # Below threshold -> miss
    assert sem_cache.lookup("tenant-a", frozenset({"secops"}), (0.0, 1.0)) is None
