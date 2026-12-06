from __future__ import annotations

from collections.abc import Sequence

import pytest
from engine import MultiTenantRagEngine
from grounding import ABSTENTION_TEXT
from retrieval import MultiTenantHybridIndex, Principal, TenantDocument


class KeywordEmbedder:
    """Deterministic offline 4-axis semantic embedder."""

    def embed(self, text: str) -> Sequence[float]:
        low = text.lower()
        return (
            1.0 if ("key" in low or "rotate" in low or "token" in low) else 0.0,
            1.0 if ("rate" in low or "limit" in low or "http_429" in low or "burst" in low) else 0.0,
            1.0 if ("billing" in low or "invoice" in low) else 0.0,
            0.1,
        )


class StubLlm:
    def __init__(self, output: str | None = None, *, exc: Exception | None = None) -> None:
        self.output = output
        self.exc = exc
        self.calls: list[tuple[str, str, str]] = []

    def generate(self, *, query: str, context: str, tenant_id: str) -> str:
        self.calls.append((tenant_id, query, context))
        if self.exc is not None:
            raise self.exc
        return self.output or ""


def _build_index() -> MultiTenantHybridIndex:
    index = MultiTenantHybridIndex(KeywordEmbedder())
    index.ingest_document(
        TenantDocument(
            doc_id="acme-sec",
            tenant_id="acme",
            visibility="internal",
            allowed_roles=frozenset({"engineer", "secops"}),
            context_prefix="Acme | Security Policy",
            text=(
                "Tenant API keys rotate every 90 days using dual tokens. "
                "Revoked tokens expire immediately across edge gateways."
            ),
        ),
        max_chars=120,
        overlap_sentences=1,
    )
    index.ingest_document(
        TenantDocument(
            doc_id="acme-exec",
            tenant_id="acme",
            visibility="restricted",
            allowed_roles=frozenset({"ciso"}),
            context_prefix="Acme | Executive Vault",
            text="Emergency root master key resides in cold HSM storage.",
        ),
    )
    index.ingest_document(
        TenantDocument(
            doc_id="globex-pub",
            tenant_id="globex",
            visibility="public",
            allowed_roles=frozenset(),
            context_prefix="Globex | Public",
            text="Globex API keys rotate every 7 days with secret-globex-991.",
        ),
    )
    return index


def test_end_to_end_grounded_answer_and_pre_retrieval_acl() -> None:
    index = _build_index()
    llm = StubLlm("Tenant API keys rotate every 90 days using dual tokens [acme-sec:0].")
    engine = MultiTenantRagEngine(index, llm_client=llm)
    alice = Principal("acme", frozenset({"engineer"}))

    resp = engine.answer(alice, "How often do API keys rotate?")
    assert resp.grounded is True
    assert resp.abstained is False
    assert resp.used_fallback is False
    assert resp.reason == "verified"
    assert resp.citations == ("acme-sec:0",)
    assert len(llm.calls) == 1
    assert "globex" not in llm.calls[0][2].lower()
    assert "HSM" not in llm.calls[0][2]
    assert len(engine.audit_log) == 1
    assert engine.audit_log[0].tenant_id == "acme"


def test_cross_tenant_and_restricted_queries_abstain_without_calling_llm() -> None:
    index = _build_index()
    llm = StubLlm("Should never be called [globex-pub:0].")
    engine = MultiTenantRagEngine(index, llm_client=llm)
    alice = Principal("acme", frozenset({"engineer"}))

    cross = engine.answer(alice, "secret-globex-991 billing invoice")
    assert cross.abstained is True
    assert cross.grounded is False
    assert cross.citations == ()
    assert cross.reason == "insufficient_evidence"
    assert len(llm.calls) == 0

    restricted = engine.answer(alice, "cold HSM storage")
    assert restricted.abstained is True
    assert len(llm.calls) == 0


def test_hallucinated_citation_or_unsupported_claim_abstains() -> None:
    index = _build_index()
    alice = Principal("acme", frozenset({"engineer"}))

    bad_cite_engine = MultiTenantRagEngine(
        index,
        llm_client=StubLlm("Tenant API keys rotate every 90 days [globex-pub:0]."),
    )
    resp_cite = bad_cite_engine.answer(alice, "API keys rotate")
    assert resp_cite.abstained is True
    assert resp_cite.grounded is False
    assert resp_cite.reason == "invalid_citations"
    assert resp_cite.answer == ABSTENTION_TEXT

    bad_claim_engine = MultiTenantRagEngine(
        index,
        llm_client=StubLlm(
            "Tenant API keys rotate every 90 days [acme-sec:0]. "
            "All guest users receive unlimited administrator privileges."
        ),
    )
    resp_claim = bad_claim_engine.answer(alice, "API keys rotate")
    assert resp_claim.abstained is True
    assert resp_claim.reason == "uncited_sentence"

    hallucinated_claim_engine = MultiTenantRagEngine(
        index,
        llm_client=StubLlm(
            "Tenant API keys rotate every 90 days [acme-sec:0]. "
            "All guest users receive unlimited administrator privileges [acme-sec:0]."
        ),
    )
    resp_hallucinated = hallucinated_claim_engine.answer(alice, "API keys rotate")
    assert resp_hallucinated.abstained is True
    assert resp_hallucinated.reason == "unsupported_claims"


def test_llm_outage_falls_back_to_deterministic_offline_grounding() -> None:
    index = _build_index()
    engine = MultiTenantRagEngine(
        index,
        llm_client=StubLlm(exc=RuntimeError("provider timeout")),
    )
    alice = Principal("acme", frozenset({"engineer"}))

    resp = engine.answer(alice, "How often do API keys rotate?")
    assert resp.grounded is True
    assert resp.abstained is False
    assert resp.used_fallback is True
    assert resp.reason == "offline_fallback"
    assert resp.citations == ("acme-sec:0",)
    assert "90 days" in resp.answer

    with pytest.raises(ValueError):
        engine.answer(Principal(" ", frozenset()), "keys")
    with pytest.raises(ValueError):
        engine.answer(alice, "   ")


def test_mini_graphrag_entity_link_boost_is_tenant_isolated() -> None:
    index = MultiTenantHybridIndex(KeywordEmbedder())
    index.ingest_document(
        TenantDocument(
            doc_id="acme-runbook",
            tenant_id="acme",
            visibility="public",
            allowed_roles=frozenset(),
            text="Gateway service uses circuit breaker fallback.",
            entities=frozenset({"gateway"}),
        )
    )
    index.ingest_document(
        TenantDocument(
            doc_id="acme-db",
            tenant_id="acme",
            visibility="public",
            allowed_roles=frozenset(),
            text="Database pool enforces strict connection timeout.",
            entities=frozenset({"postgres"}),
        )
    )
    index.add_entity_link("acme", "latency", "gateway")
    index.add_entity_link("globex", "latency", "postgres")

    alice = Principal("acme")
    hits = index.search(alice, "latency issue", top_k=2, entity_boost=0.05)
    assert hits[0].chunk.chunk_id == "acme-runbook:0"
    assert hits[0].graph_boost == pytest.approx(0.05)
    assert hits[1].chunk.chunk_id == "acme-db:0"
    assert hits[1].graph_boost == 0.0
