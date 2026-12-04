from __future__ import annotations

from collections.abc import Callable

from rag_reference import MultiTenantRagReference, Principal


def test_cross_tenant_isolation_blocks_other_tenant_docs(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure Tenant A cannot retrieve or leak Tenant B's public or private chunks."""
    engine = engine_factory()
    alice = Principal("acme", frozenset({"engineer"}))

    resp = engine.answer(alice, "Globex secret vault burst quotas")
    assert resp.abstained is True
    assert resp.grounded is False
    assert resp.citations == ()
    assert resp.reason == "insufficient_evidence"
    assert "globex-vault:0" not in resp.answer
    assert "secret-globex-991" not in resp.answer


def test_fabricated_citation_triggers_abstention(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure fabricated [fake-doc:99] citations force safe abstention."""
    engine = engine_factory()
    alice = Principal("acme", frozenset({"engineer"}))

    resp = engine.answer(
        alice,
        "How often do Acme API keys rotate?",
        generator=lambda _q, _ctx: "Acme tenant API keys rotate every 90 days [fake-doc:99].",
    )
    assert resp.abstained is True
    assert resp.grounded is False
    assert resp.citations == ()
    assert resp.reason == "invalid_citations"


def test_ungrounded_claim_triggers_abstention(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure sentences lacking lexical support or citations trigger abstention."""
    engine = engine_factory()
    alice = Principal("acme", frozenset({"engineer"}))

    resp = engine.answer(
        alice,
        "How often do Acme API keys rotate?",
        generator=lambda _q, _ctx: (
            "Acme tenant API keys rotate every 90 days [acme-keys:0]. "
            "All billing limits are waived on weekends."
        ),
    )
    assert resp.abstained is True
    assert resp.grounded is False
    assert resp.citations == ()
    assert resp.reason == "uncited_sentence"
