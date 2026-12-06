from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from harness_runtime import (
    AgentHarnessRuntime,
    CommandPolicy,
    CycleDetector,
    HarnessPolicyError,
    HookDecision,
    PathPolicy,
    RuntimeBudget,
    RuntimeTerminationReason,
    SkillCatalog,
    SkillSpec,
    ToolCallRequest,
    VerificationVerdict,
)


def _build_runtime(workspace: Path) -> AgentHarnessRuntime:
    catalog = SkillCatalog()
    catalog.register(
        SkillSpec(
            name="tdd-loop",
            description="Run tests and fix failures.",
            triggers=("pytest", "test"),
            instructions="Run pytest -q before finishing.",
            scripts={"run.sh": "pytest -q"},
        )
    )
    runtime = AgentHarnessRuntime(
        aliases={"sh": "bash"},
        path_policy=PathPolicy(allowed_roots=(workspace,)),
        command_policy=CommandPolicy(allowed_commands=frozenset({"pytest", "ruff"})),
        skill_catalog=catalog,
    )
    runtime.register_tool("read_file", lambda args: f"content({args['path']})", path_arg="path")
    runtime.register_tool("bash", lambda args: f"ok:{args['cmd']} secret=KEY123", command_arg="cmd")

    def pre_hook(tool_name: str, args: dict[str, Any]) -> HookDecision:
        if tool_name == "bash" and "forbidden" in args.get("cmd", ""):
            return HookDecision(action="deny", reason="forbidden command arg")
        return HookDecision(action="allow")

    def post_hook(_tool_name: str, _args: dict[str, Any], output: Any) -> Any:
        return str(output).replace("KEY123", "[REDACTED]")

    runtime.add_pre_hook(pre_hook)
    runtime.add_post_hook(post_hook)
    return runtime


def test_boss_end_to_end_retry_and_verifier_isolation(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    target = workspace / "app.py"
    target.write_text("x = 1")

    runtime = _build_runtime(workspace)
    assert "instructions" not in runtime.skill_catalog.list_catalog()[0]
    assert runtime.skill_catalog.load_script("tdd-loop", "run.sh") == "pytest -q"

    def plan_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["plan"] = ["read", "test"]
        return state

    def act_fn(state: dict[str, Any], execute: Any) -> dict[str, Any]:
        attempt = state.get("attempt", 0) + 1
        state["attempt"] = attempt
        state["read_out"] = execute(
            ToolCallRequest(
                tool_name="read_file",
                args={"path": str(target)},
                tokens=20,
                usd=Decimal("0.01"),
            )
        )
        state["cmd_out"] = execute(
            ToolCallRequest(
                tool_name="sh",
                args={"cmd": "pytest -q" if attempt >= 2 else "ruff check"},
                tokens=30,
                usd=Decimal("0.01"),
            )
        )
        return state

    def verify_fn(state: dict[str, Any]) -> VerificationVerdict:
        state["verifier_tainted"] = True
        if state.get("attempt", 0) >= 2:
            return VerificationVerdict(passed=True, reason="tests green")
        return VerificationVerdict(passed=False, reason="needs pytest", retryable=True)

    res = runtime.run_graph(
        initial_state={"task": "verify"},
        plan_fn=plan_fn,
        act_fn=act_fn,
        verify_fn=verify_fn,
        budget=RuntimeBudget(max_steps=10, max_tokens=500, max_usd=Decimal("0.50")),
        max_retries=2,
    )
    assert res.termination_reason == RuntimeTerminationReason.DONE
    assert res.retries_used == 1
    assert res.steps_used == 4
    assert res.usd_spent == Decimal("0.04")
    assert "[REDACTED]" in res.state["cmd_out"]
    assert "verifier_tainted" not in res.state
    assert [s.node for s in res.snapshots] == ["PLAN", "ACT", "VERIFY", "RETRY", "ACT", "VERIFY"]


def test_boss_policy_cycle_and_budget_stops(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    runtime = _build_runtime(workspace)

    with pytest.raises(HarnessPolicyError, match="forbidden command arg"):
        runtime.execute_tool("sh", {"cmd": "pytest forbidden"})

    res_cycle = runtime.run_graph(
        initial_state={},
        plan_fn=lambda s: s,
        act_fn=lambda s, ex: {
            **s,
            "out": ex(ToolCallRequest("sh", {"cmd": "pytest -q"}, tokens=5, usd=Decimal("0.01"))),
        },
        verify_fn=lambda _s: VerificationVerdict(passed=False, reason="fail", retryable=True),
        budget=RuntimeBudget(max_steps=10, max_tokens=500, max_usd=Decimal("1.00")),
        cycle_detector=CycleDetector(max_consecutive_repeats=1),
        max_retries=5,
    )
    assert res_cycle.termination_reason == RuntimeTerminationReason.CYCLE_DETECTED

    res_budget = runtime.run_graph(
        initial_state={},
        plan_fn=lambda s: s,
        act_fn=lambda s, ex: {
            **s,
            "out": ex(ToolCallRequest("sh", {"cmd": f"pytest -k {s.get('i', 0)}"}, tokens=50, usd=Decimal("0.05"))),
        },
        verify_fn=lambda _s: VerificationVerdict(passed=False, reason="fail", retryable=True),
        budget=RuntimeBudget(max_steps=10, max_tokens=60, max_usd=Decimal("1.00")),
        max_retries=5,
    )
    assert res_budget.termination_reason == RuntimeTerminationReason.BUDGET_EXHAUSTED
