from __future__ import annotations

import pytest
from context_compactor import ContextBudgetError, ContextCompactor, Turn


def test_compactor_preserves_system_pinned_and_recent_turns() -> None:
    compactor = ContextCompactor(
        system_prompt="You are a concise support agent.",
        max_tokens=80,
        recent_turns_to_keep=2,
    )
    history = [
        Turn(role="user", content="My account tier is enterprise.", pinned=True),
        Turn(role="user", content="First old question about invoices and billing cycles."),
        Turn(role="assistant", content="First old answer explaining monthly invoice PDFs."),
        Turn(role="user", content="Second old question about SSO metadata XML."),
        Turn(role="user", content="Latest user question: reset MFA now."),
        Turn(role="assistant", content="Latest assistant reply: MFA link sent."),
    ]
    res = compactor.compact(history, pinned_facts=["locale=en-US"])

    assert res.total_tokens <= 80
    assert res.kept_recent_count == 2
    assert res.dropped_turn_count == 3
    assert "locale=en-US" in res.pinned_facts
    assert "[user] My account tier is enterprise." in res.pinned_facts
    assert res.messages[0] == {"role": "system", "content": "You are a concise support agent."}
    assert "PINNED_FACTS:" in res.messages[1]["content"]
    assert res.compacted_summary.startswith("[COMPACTED_HISTORY]")
    assert res.messages[-2]["content"] == "Latest user question: reset MFA now."
    assert res.messages[-1]["content"] == "Latest assistant reply: MFA link sent."


def test_compactor_evicts_recent_turns_under_tight_budget() -> None:
    compactor = ContextCompactor(
        system_prompt="System.",
        max_tokens=10,
        recent_turns_to_keep=3,
    )
    history = [
        Turn(role="user", content="one two three four five six"),
        Turn(role="assistant", content="seven eight nine ten eleven twelve"),
        Turn(role="user", content="short tail"),
    ]
    res = compactor.compact(history)
    assert res.total_tokens <= 10
    assert res.kept_recent_count < 3
    assert res.dropped_turn_count >= 2


def test_compactor_raises_when_mandatory_base_exceeds_budget() -> None:
    compactor = ContextCompactor(
        system_prompt="One two three four five six seven eight.",
        max_tokens=5,
    )
    with pytest.raises(ContextBudgetError):
        compactor.compact([Turn(role="user", content="hi")], pinned_facts=["tier=pro"])

    with pytest.raises(ValueError):
        ContextCompactor("sys", max_tokens=0)
    with pytest.raises(ValueError):
        ContextCompactor("sys", max_tokens=10, recent_turns_to_keep=-1)
