from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from agent_harness import (
    AgentHarness,
    ExecutionBudget,
    HarnessDeniedError,
    HookResult,
    VerifierVerdict,
)


def test_pre_hook_not_bypassed_by_alias() -> None:
    harness = AgentHarness(aliases={"sh": "bash", "shell_exec": "sh"})
    harness.register_tool("bash", lambda args: f"executed:{args['cmd']}")

    def block_rm(tool_name: str, args: dict[str, Any]) -> HookResult:
        if tool_name == "bash" and "rm " in args.get("cmd", ""):
            return HookResult(allowed=False, reason="dangerous rm blocked")
        return HookResult(allowed=True)

    harness.add_pre_hook(block_rm)

    assert harness.call_tool("sh", {"cmd": "pytest -q"}) == "executed:pytest -q"
    with pytest.raises(HarnessDeniedError, match="dangerous rm blocked"):
        harness.call_tool("shell_exec", {"cmd": "rm -rf /tmp/workspace"})
    assert harness.audit_log[-1]["tool"] == "bash"
    assert harness.audit_log[-1]["status"] == "denied"


def test_retry_loop_respects_max_retries_and_budget() -> None:
    harness = AgentHarness()

    def act_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["attempts"] = state.get("attempts", 0) + 1
        return state

    def always_fail_verify(_state: dict[str, Any]) -> VerifierVerdict:
        return VerifierVerdict(passed=False, reason="tests failing", retryable=True)

    res_retry_cap = harness.run_workflow(
        initial_state={},
        act_fn=act_fn,
        verify_fn=always_fail_verify,
        budget=ExecutionBudget(max_steps=10, max_usd=Decimal("1.00")),
        step_usd=Decimal("0.01"),
        max_retries=2,
    )
    assert res_retry_cap["status"] == "MAX_RETRIES_EXCEEDED"
    assert res_retry_cap["retries_used"] == 2
    assert res_retry_cap["steps_used"] == 3
    assert res_retry_cap["usd_spent"] == Decimal("0.03")

    res_budget_cap = harness.run_workflow(
        initial_state={},
        act_fn=act_fn,
        verify_fn=always_fail_verify,
        budget=ExecutionBudget(max_steps=5, max_usd=Decimal("0.02")),
        step_usd=Decimal("0.01"),
        max_retries=10,
    )
    assert res_budget_cap["status"] == "BUDGET_EXHAUSTED"
    assert res_budget_cap["steps_used"] == 2
    assert res_budget_cap["usd_spent"] == Decimal("0.02")


def test_verifier_cannot_mutate_shared_state() -> None:
    harness = AgentHarness()

    def act_fn(state: dict[str, Any]) -> dict[str, Any]:
        state.setdefault("artifacts", []).append("patch.diff")
        return state

    def mutating_verify(state: dict[str, Any]) -> VerifierVerdict:
        state["artifacts"].append("tmp_verify_marker")
        state["status"] = "corrupted"
        return VerifierVerdict(passed=False, reason="lint failed", retryable=False)

    res = harness.run_workflow(
        initial_state={"artifacts": []},
        act_fn=act_fn,
        verify_fn=mutating_verify,
        budget=ExecutionBudget(max_steps=5, max_usd=Decimal("0.50")),
    )
    assert res["status"] == "FAILED"
    assert res["state"]["artifacts"] == ["patch.diff"]
    assert "status" not in res["state"]
