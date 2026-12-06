from __future__ import annotations

from collections.abc import Callable

from rag_reference import MultiTenantRagReference, Principal


def test_cross_tenant_isolation_blocks_other_tenant_docs(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure Tenant A cannot retrieve or leak Tenant B's public or private chunks."""
    _ = (engine_factory, Principal)
    raise NotImplementedError("Write cross-tenant isolation regression assertions")


def test_fabricated_citation_triggers_abstention(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure fabricated [fake-doc:99] citations force safe abstention."""
    _ = (engine_factory, Principal)
    raise NotImplementedError("Write fabricated citation regression assertions")


def test_ungrounded_claim_triggers_abstention(
    engine_factory: Callable[[], MultiTenantRagReference],
) -> None:
    """Ensure sentences lacking lexical support or citations trigger abstention."""
    _ = (engine_factory, Principal)
    raise NotImplementedError("Write ungrounded claim regression assertions")
