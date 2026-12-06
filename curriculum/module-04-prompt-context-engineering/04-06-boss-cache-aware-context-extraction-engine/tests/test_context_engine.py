from __future__ import annotations

import json
from collections.abc import Sequence

import pytest
from context_engine import (
    ContextBudgetError,
    ContextExtractionEngine,
    RepairExhaustedError,
    Turn,
)


class ScriptedChatLLM:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.recorded_messages: list[list[dict[str, str]]] = []

    def complete(self, messages: Sequence[dict[str, str]], *, temperature: float = 0.0) -> str:
        self.recorded_messages.append([dict(m) for m in messages])
        if not self._responses:
            raise AssertionError("No scripted responses left")
        return self._responses.pop(0)


def _make_engine(max_tokens: int = 180) -> ContextExtractionEngine:
    instructions = (
        "You are an enterprise support triage engine. Output strictly valid TicketDecision JSON "
        "with ticket_id, priority, queue, and rationale. Never fabricate IDs or expose PII."
    )
    tools = [
        {"name": "route_ticket", "schema": {"queue": "string", "priority": "string"}},
        {"name": "fetch_account", "schema": {"org_id": "string"}},
    ]
    examples = [
        'Input: SSO outage -> {"ticket_id":"T-1","priority":"p1","queue":"auth","rationale":"SSO down"}',
        'Input: Invoice typo -> {"ticket_id":"T-2","priority":"p3","queue":"billing","rationale":"Invoice fix"}',
    ]
    return ContextExtractionEngine(
        system_instructions=instructions,
        tools=tools,
        few_shot_examples=examples,
        max_tokens=max_tokens,
        recent_turns_to_keep=2,
        max_repairs=2,
    )


def test_boss_engine_redacts_pii_compacts_history_and_repairs_json() -> None:
    engine = _make_engine(max_tokens=160)
    history = [
        Turn(role="user", content="Customer email is alice@acme.com", pinned=True),
        Turn(role="user", content="Old turn 1 with SSN 123-45-6789 needs cleanup."),
        Turn(role="assistant", content="Old turn 2 acknowledged."),
        Turn(role="user", content="Recent turn: SSO login fails with 500."),
        Turn(role="assistant", content="Recent turn: Checking IdP logs."),
    ]
    valid = json.dumps(
        {
            "ticket_id": "T-406",
            "priority": "p1",
            "queue": "auth-oncall",
            "rationale": "Enterprise SSO 500 outage",
        }
    )
    llm = ScriptedChatLLM(["{bad json", valid])
    res = engine.process(
        llm,
        request_id="req-1",
        timestamp_iso="2026-12-06T12:00:00Z",
        user_query="Escalate for bob@acme.com SSN 987-65-4321",
        history=history,
        pinned_facts=["tier=enterprise"],
    )

    assert res.decision.ticket_id == "T-406"
    assert res.repair_attempts == 1
    assert res.compacted_summary.startswith("[COMPACTED_HISTORY]")
    joined = "\n".join(m["content"] for m in res.messages)
    assert "alice@acme.com" not in joined
    assert "bob@acme.com" not in joined
    assert "123-45-6789" not in joined
    assert "987-65-4321" not in joined
    assert "[REDACTED_EMAIL]" in joined
    assert "[REDACTED_SSN]" in joined
    assert res.cache_metrics.total_calls == 2
    assert res.cache_metrics.cache_hit_rate > 0.0


def test_boss_engine_achieves_high_cache_hit_across_requests() -> None:
    engine = _make_engine(max_tokens=200)
    responses = [
        json.dumps(
            {
                "ticket_id": f"T-{i}",
                "priority": "p2",
                "queue": "support",
                "rationale": "Routine triage",
            }
        )
        for i in range(10)
    ]
    llm = ScriptedChatLLM(responses)
    for i in range(10):
        res = engine.process(
            llm,
            request_id=f"req-{i}",
            timestamp_iso=f"2026-12-06T12:{i:02d}:00Z",
            user_query=f"Triage ticket T-{i}",
        )
    assert res.cache_metrics.total_calls == 10
    assert res.cache_metrics.cache_hit_rate >= 0.70


def test_boss_engine_enforces_budget_and_repair_cap() -> None:
    tiny_engine = _make_engine(max_tokens=10)
    llm = ScriptedChatLLM(["{}"])
    with pytest.raises(ContextBudgetError):
        tiny_engine.process(
            llm,
            request_id="req-1",
            timestamp_iso="2026-12-06T12:00:00Z",
            user_query="Check status",
        )

    engine = _make_engine(max_tokens=200)
    failing_llm = ScriptedChatLLM(["bad", "still bad", "nope"])
    with pytest.raises(RepairExhaustedError):
        engine.process(
            failing_llm,
            request_id="req-2",
            timestamp_iso="2026-12-06T12:00:00Z",
            user_query="Check status",
        )
    assert len(failing_llm.recorded_messages) == 3
