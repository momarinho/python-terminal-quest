from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from bounded_loop import (
    AgentTurn,
    BoundedAgentLoop,
    BudgetExceededError,
    LoopBudget,
    LoopTerminationReason,
    RepeatDetector,
)


def test_loop_budget_atomic_charge() -> None:
    budget = LoopBudget(max_steps=3, max_tokens=100, max_usd=Decimal("0.05"))
    budget.charge(steps=1, tokens=40, usd=Decimal("0.02"))
    assert budget.steps_used == 1

    with pytest.raises(BudgetExceededError) as exc_info:
        budget.charge(steps=1, tokens=70, usd=Decimal("0.01"))
    assert exc_info.value.reason == LoopTerminationReason.BUDGET_EXHAUSTED
    assert budget.tokens_used == 40
    assert budget.steps_used == 1


def test_repeat_and_ping_pong_detection() -> None:
    detector = RepeatDetector(max_consecutive_repeats=2)
    assert detector.record_and_check("read_file", {"path": "a.py", "line": 1}) is False
    assert detector.record_and_check("read_file", {"line": 1, "path": "a.py"}) is False
    assert detector.record_and_check("read_file", {"path": "a.py", "line": 1}) is True

    ping_pong = RepeatDetector(max_consecutive_repeats=2)
    assert ping_pong.record_and_check("read", {"p": "a.py"}) is False
    assert ping_pong.record_and_check("test", {"q": True}) is False
    assert ping_pong.record_and_check("read", {"p": "a.py"}) is False
    assert ping_pong.record_and_check("test", {"q": True}) is True


def test_bounded_loop_completes_and_terminates_gracefully() -> None:
    budget = LoopBudget(max_steps=5, max_tokens=500, max_usd=Decimal("0.10"))
    loop = BoundedAgentLoop(budget=budget)
    turns = iter(
        [
            AgentTurn(
                action="tool_call",
                tool_name="read",
                args={"path": "app.py"},
                tokens=50,
                usd=Decimal("0.01"),
            ),
            AgentTurn(
                action="final_answer",
                answer="Fixed bug.",
                tokens=40,
                usd=Decimal("0.01"),
            ),
        ]
    )
    res = loop.run(lambda _trace: next(turns), lambda tool, args: f"{tool}:{args['path']}")
    assert res.termination_reason == LoopTerminationReason.COMPLETED
    assert res.final_answer == "Fixed bug."
    assert res.steps_taken == 2
    assert res.usd_spent == Decimal("0.02")

    # Cycle termination without crashing
    cycle_loop = BoundedAgentLoop(
        budget=LoopBudget(max_steps=10, max_tokens=1000, max_usd=Decimal("1.00"))
    )
    cycle_res = cycle_loop.run(
        lambda _trace: AgentTurn(
            action="tool_call",
            tool_name="pytest",
            args={"k": "test_x"},
            tokens=10,
            usd=Decimal("0.001"),
        ),
        lambda _t, _a: "failed",
    )
    assert cycle_res.termination_reason == LoopTerminationReason.CYCLE_DETECTED
    assert cycle_res.final_answer is None
    assert cycle_res.steps_taken == 3

    # Tool error limit termination
    err_loop = BoundedAgentLoop(
        budget=LoopBudget(max_steps=10, max_tokens=1000, max_usd=Decimal("1.00")),
        max_consecutive_errors=2,
    )
    step_num = 0

    def failing_planner(_trace: list[dict[str, Any]]) -> AgentTurn:
        nonlocal step_num
        step_num += 1
        return AgentTurn(action="tool_call", tool_name="cmd", args={"i": step_num}, tokens=5)

    def boom(_tool: str, _args: dict[str, Any]) -> Any:
        raise RuntimeError("transient failure")

    err_res = err_loop.run(failing_planner, boom)
    assert err_res.termination_reason == LoopTerminationReason.TOOL_ERROR_LIMIT
    assert err_res.steps_taken == 2
