from decimal import Decimal

import pytest
from state_machine import (
    AgentStateMachine,
    BudgetExceededError,
    BudgetLedger,
    GlobalBudget,
    InvalidTransitionError,
    PhaseOutput,
)


class HappyPathHandler:
    def on_plan(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("ACT", f"Plan for {context['goal']}", tokens_used=120, cost_usd=Decimal("0.0012"))

    def on_act(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("VERIFY", "Executed lookup", tokens_used=200, cost_usd=Decimal("0.0020"))

    def on_verify(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("DONE", "Verified ok", tokens_used=80, cost_usd=Decimal("0.0008"))


class RetryVerifyHandler:
    def on_plan(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("ACT", "Retry plan", tokens_used=50, cost_usd=Decimal("0.0005"))

    def on_act(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("VERIFY", "Retry act", tokens_used=50, cost_usd=Decimal("0.0005"))

    def on_verify(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("PLAN", "Check failed", tokens_used=50, cost_usd=Decimal("0.0005"))


class IllegalJumpHandler(HappyPathHandler):
    def on_plan(self, context: dict[str, str], step: int) -> PhaseOutput:
        return PhaseOutput("VERIFY", "Skip ACT", tokens_used=10, cost_usd=Decimal("0.0001"))


def test_happy_path_plan_act_verify_done_and_exact_decimal_budget() -> None:
    budget = GlobalBudget(max_steps=5, max_tokens=1000, max_usd=Decimal("0.0100"))
    machine = AgentStateMachine(budget, HappyPathHandler())

    result = machine.run("triage alert #42")

    assert result.final_phase == "DONE"
    assert result.halt_reason == "COMPLETED"
    assert result.steps_used == 3
    assert result.tokens_used == 400
    assert result.usd_spent == Decimal("0.0040")
    assert result.remaining_steps == 2
    assert result.remaining_tokens == 600
    assert result.remaining_usd == Decimal("0.0060")
    assert [(t.from_phase, t.to_phase) for t in result.history] == [
        ("PLAN", "ACT"),
        ("ACT", "VERIFY"),
        ("VERIFY", "DONE"),
    ]


def test_budget_ledger_atomic_rejection_and_usd_halt() -> None:
    budget = GlobalBudget(max_steps=10, max_tokens=500, max_usd=Decimal("0.0035"))
    ledger = BudgetLedger(budget)
    ledger.consume(steps=1, tokens=200, cost_usd=Decimal("0.0020"))

    with pytest.raises(BudgetExceededError) as exc_info:
        ledger.consume(steps=1, tokens=100, cost_usd=Decimal("0.0020"))
    assert exc_info.value.reason == "USD_BUDGET_EXCEEDED"
    assert ledger.steps_used == 1
    assert ledger.tokens_used == 200
    assert ledger.usd_spent == Decimal("0.0020")

    machine = AgentStateMachine(
        GlobalBudget(max_steps=10, max_tokens=1000, max_usd=Decimal("0.0030")),
        HappyPathHandler(),
    )
    res = machine.run("expensive task")
    assert res.final_phase == "HALTED"
    assert res.halt_reason == "USD_BUDGET_EXCEEDED"
    assert res.usd_spent <= Decimal("0.0030")


def test_step_budget_token_budget_and_verify_exhaustion_halt() -> None:
    step_limited = AgentStateMachine(
        GlobalBudget(max_steps=2, max_tokens=5000, max_usd=Decimal("1.00")),
        HappyPathHandler(),
    ).run("short step limit")
    assert step_limited.final_phase == "HALTED"
    assert step_limited.halt_reason == "STEP_BUDGET_EXCEEDED"
    assert step_limited.steps_used == 2

    token_limited = AgentStateMachine(
        GlobalBudget(max_steps=10, max_tokens=250, max_usd=Decimal("1.00")),
        HappyPathHandler(),
    ).run("short token limit")
    assert token_limited.final_phase == "HALTED"
    assert token_limited.halt_reason == "TOKEN_BUDGET_EXCEEDED"
    assert token_limited.tokens_used <= 250

    exhausted = AgentStateMachine(
        GlobalBudget(max_steps=20, max_tokens=5000, max_usd=Decimal("1.00")),
        RetryVerifyHandler(),
    ).run("flaky verify", max_verify_cycles=2)
    assert exhausted.final_phase == "HALTED"
    assert exhausted.halt_reason == "VERIFICATION_EXHAUSTED"
    assert exhausted.steps_used == 6


def test_illegal_transitions_raise_invalid_transition_error() -> None:
    machine = AgentStateMachine(
        GlobalBudget(max_steps=5, max_tokens=500, max_usd=Decimal("1.00")),
        IllegalJumpHandler(),
    )
    with pytest.raises(InvalidTransitionError):
        machine.run("illegal jump")

    done_machine = AgentStateMachine(
        GlobalBudget(max_steps=5, max_tokens=500, max_usd=Decimal("1.00")),
        HappyPathHandler(),
    )
    done_machine.run("finish")
    with pytest.raises(InvalidTransitionError):
        done_machine.transition("PLAN")
