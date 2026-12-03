from decimal import Decimal

import pytest
from prompt_guard import (
    BudgetExceededError,
    ChatMessage,
    ModelPricing,
    estimate_request_cost_usd,
    estimate_tokens,
    prepare_budgeted_prompt,
    scrub_pii,
    trim_conversation_history,
)


def test_scrub_pii_redacts_system_history_and_query() -> None:
    raw = (
        "Contact ana@acme.io (CPF 123.456.789-00, SSN 123-45-6789) "
        "with Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc and key sk-liveSecretKey9988."
    )
    scrubbed = scrub_pii(raw)
    assert "ana@acme.io" not in scrubbed
    assert "123.456.789-00" not in scrubbed
    assert "123-45-6789" not in scrubbed
    assert "eyJhbGciOiJIUzI1NiJ9.abc" not in scrubbed
    assert "sk-liveSecretKey9988" not in scrubbed
    assert "[EMAIL_REDACTED]" in scrubbed
    assert "[GOV_ID_REDACTED]" in scrubbed
    assert "Bearer [TOKEN_REDACTED]" in scrubbed
    assert "[API_KEY_REDACTED]" in scrubbed

    budgeted = prepare_budgeted_prompt(
        system_prompt="Tenant ops key ghp_superSecretToken12345",
        history=[ChatMessage(role="user", content="My key is AIzaSyDummyKey123456")],
        current_query="Reply to ops@acme.io",
        max_tokens=100,
    )
    joined = "\n".join(m.content for m in budgeted.messages)
    assert "ghp_superSecretToken12345" not in joined
    assert "AIzaSyDummyKey123456" not in joined
    assert "ops@acme.io" not in joined


def test_trim_history_preserves_system_and_latest_turns() -> None:
    system = "Be concise."
    history = [
        ChatMessage(role="user", content="Old turn 1 with very long context padding here " * 3),
        ChatMessage(role="assistant", content="Old reply 1 " * 6),
        ChatMessage(role="user", content="Recent user alice@example.com"),
        ChatMessage(role="assistant", content="Recent ok"),
    ]
    trimmed = trim_conversation_history(system, history, "Next question?", max_tokens=26)

    assert trimmed[0].role == "system"
    assert trimmed[-1].role == "user"
    assert trimmed[-1].content == "Next question?"
    assert sum(estimate_tokens(m.content) for m in trimmed) <= 26
    assert any("Recent ok" in m.content for m in trimmed)
    assert all("alice@example.com" not in m.content for m in trimmed)


def test_usd_budget_trims_turns_and_uses_decimal_precision() -> None:
    pricing = ModelPricing(input_per_1k=Decimal("0.010"), output_per_1k=Decimal("0.030"))
    assert estimate_request_cost_usd(250, 100, pricing) == Decimal("0.005500")

    history = [
        ChatMessage(role="user", content="A" * 400),
        ChatMessage(role="assistant", content="B" * 40),
    ]
    budgeted = prepare_budgeted_prompt(
        system_prompt="Sys",
        history=history,
        current_query="Ask",
        max_tokens=500,
        pricing=pricing,
        max_cost_usd=Decimal("0.001000"),
        max_output_tokens=25,
    )
    assert budgeted.reserved_cost_usd <= Decimal("0.001000")
    assert [m.content for m in budgeted.messages] == ["Sys", "B" * 40, "Ask"]


def test_raises_when_mandatory_prompt_exceeds_token_or_usd_budget() -> None:
    with pytest.raises(BudgetExceededError):
        trim_conversation_history("System " * 20, [], "Query " * 20, max_tokens=10)

    pricing = ModelPricing(input_per_1k=Decimal("0.010"), output_per_1k=Decimal("0.030"))
    with pytest.raises(BudgetExceededError):
        prepare_budgeted_prompt(
            system_prompt="System prompt",
            history=[],
            current_query="User query",
            max_tokens=100,
            pricing=pricing,
            max_cost_usd=Decimal("0.001000"),
            max_output_tokens=100,
        )

    with pytest.raises(ValueError):
        prepare_budgeted_prompt("Sys", [], "Ask", max_tokens=50, max_cost_usd=Decimal("0.01"))
