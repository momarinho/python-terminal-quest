from __future__ import annotations

import json

import pytest
from prompt_chain import (
    ChainReport,
    RepairExhaustedError,
    TicketExtraction,
    extract_with_repair,
    run_triage_chain,
    self_consistency_vote,
)


class ScriptedLLM:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, float]] = []

    def complete(self, prompt: str, *, temperature: float = 0.0) -> str:
        self.calls.append((prompt, temperature))
        if not self._responses:
            raise AssertionError("No scripted responses left")
        return self._responses.pop(0)


def test_extract_with_repair_succeeds_after_validation_feedback() -> None:
    bad_json = json.dumps({"ticket_id": "T-1", "category": "billing"})
    extra_field_json = json.dumps(
        {
            "ticket_id": "T-1",
            "category": "billing",
            "severity": "high",
            "summary": "Double charge",
            "unexpected": True,
        }
    )
    valid_json = json.dumps(
        {
            "ticket_id": "T-1",
            "category": "billing",
            "severity": "high",
            "summary": "Double charge on invoice",
        }
    )
    llm = ScriptedLLM([bad_json, extra_field_json, valid_json])
    model, repairs = extract_with_repair(llm, "Extract ticket", TicketExtraction, max_repairs=2)
    assert model.ticket_id == "T-1"
    assert model.severity == "high"
    assert repairs == 2
    assert len(llm.calls) == 3
    assert "validation" in llm.calls[1][0].lower() or "error" in llm.calls[1][0].lower()


def test_extract_with_repair_raises_when_budget_exhausted() -> None:
    llm = ScriptedLLM(["not json", "still not json"])
    with pytest.raises(RepairExhaustedError):
        extract_with_repair(llm, "Extract ticket", TicketExtraction, max_repairs=1)
    assert len(llm.calls) == 2

    with pytest.raises(ValueError):
        extract_with_repair(llm, "Extract", TicketExtraction, max_repairs=-1)


def test_self_consistency_vote_majority_and_tie_break() -> None:
    llm = ScriptedLLM(["Reason...\nANSWER: billing", "ANSWER: infra", "Reason...\nANSWER: billing"])
    res = self_consistency_vote(
        llm,
        "Classify queue",
        num_samples=3,
        temperature=0.6,
        extractor=lambda s: s.split("ANSWER:")[-1].strip(),
    )
    assert res.winner == "billing"
    assert res.vote_counts == {"billing": 2, "infra": 1}
    assert res.total_samples == 3
    assert res.tie_broken is False
    assert all(temp == 0.6 for _, temp in llm.calls)

    tie_llm = ScriptedLLM(["tier-2", "tier-1", "tier-2", "tier-1"])
    tie_res = self_consistency_vote(tie_llm, "Route", num_samples=4)
    assert tie_res.winner == "tier-2"
    assert tie_res.tie_broken is True

    with pytest.raises(ValueError):
        self_consistency_vote(tie_llm, "Route", num_samples=0)


def test_run_triage_chain_passes_state_across_three_stages() -> None:
    valid_ticket = json.dumps(
        {
            "ticket_id": "T-402",
            "category": "auth",
            "severity": "critical",
            "summary": "SSO outage for enterprise org",
        }
    )
    llm = ScriptedLLM(
        [
            "{broken",
            valid_ticket,
            "sec-oncall",
            "billing",
            "sec-oncall",
            "Page sec-oncall immediately for T-402.",
        ]
    )
    report = run_triage_chain(llm, "Enterprise SSO down!", max_repairs=2, num_votes=3)
    assert isinstance(report, ChainReport)
    assert report.repair_attempts == 1
    assert report.extraction.ticket_id == "T-402"
    assert report.consensus.winner == "sec-oncall"
    assert report.final_action == "Page sec-oncall immediately for T-402."
    assert "T-402" in llm.calls[2][0]
    assert "sec-oncall" in llm.calls[5][0]
