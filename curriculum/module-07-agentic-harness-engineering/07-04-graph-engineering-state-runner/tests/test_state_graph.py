from __future__ import annotations

from typing import Any

from state_graph import StateGraphRunner, VerificationVerdict


def test_graph_happy_path_and_snapshots() -> None:
    def plan_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["plan"] = ["edit", "test"]
        return state

    def act_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["attempt"] = state.get("attempt", 0) + 1
        state["artifacts"] = ["patch_v1"]
        return state

    def verify_fn(state: dict[str, Any]) -> VerificationVerdict:
        # Attempt to mutate verifier's copy; runner must discard this mutation.
        state["artifacts"].append("CORRUPTED_BY_VERIFIER")
        state["verifier_secret"] = "should_not_leak"
        return VerificationVerdict(passed=True, reason="all tests green")

    runner = StateGraphRunner(plan_fn=plan_fn, act_fn=act_fn, verify_fn=verify_fn)
    initial = {"task": "fix bug"}
    result = runner.run(initial)

    assert result.final_node == "DONE"
    assert result.retries_used == 0
    assert result.state["artifacts"] == ["patch_v1"]
    assert "verifier_secret" not in result.state
    assert result.state["verification"] == {
        "passed": True,
        "reason": "all tests green",
        "retryable": True,
    }
    assert [s.node for s in result.snapshots] == ["PLAN", "ACT", "VERIFY"]
    assert "artifacts" not in result.snapshots[0].state


def test_graph_retry_and_exhaustion() -> None:
    def plan_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["plan"] = ["patch"]
        return state

    def act_fn(state: dict[str, Any]) -> dict[str, Any]:
        state["attempt"] = state.get("attempt", 0) + 1
        return state

    def verify_fn(state: dict[str, Any]) -> VerificationVerdict:
        if state["attempt"] >= 2:
            return VerificationVerdict(passed=True, reason="fixed on retry")
        return VerificationVerdict(passed=False, reason="test failed", retryable=True)

    def retry_fn(state: dict[str, Any], verdict: VerificationVerdict) -> dict[str, Any]:
        state.setdefault("retry_reasons", []).append(verdict.reason)
        return state

    runner = StateGraphRunner(
        plan_fn=plan_fn,
        act_fn=act_fn,
        verify_fn=verify_fn,
        retry_fn=retry_fn,
        max_retries=2,
    )
    res = runner.run({"task": "retry flow"})
    assert res.final_node == "DONE"
    assert res.retries_used == 1
    assert res.state["retry_reasons"] == ["test failed"]
    assert [s.node for s in res.snapshots] == ["PLAN", "ACT", "VERIFY", "RETRY", "ACT", "VERIFY"]


def test_edge_guard_and_max_transitions() -> None:
    runner = StateGraphRunner(
        plan_fn=lambda s: s,
        act_fn=lambda s: s,
        verify_fn=lambda _s: VerificationVerdict(passed=True, reason="ok"),
        edge_guards={("ACT", "VERIFY"): lambda s: bool(s.get("ready", False))},
    )
    res = runner.run({"ready": False})
    assert res.final_node == "FAILED"
    assert res.state["last_error"] == "edge_guard_blocked:ACT->VERIFY"
    assert res.snapshots[-1].next_node == "FAILED"

    loop_runner = StateGraphRunner(
        plan_fn=lambda s: s,
        act_fn=lambda s: s,
        verify_fn=lambda _s: VerificationVerdict(passed=False, reason="still failing", retryable=True),
        max_retries=10,
        max_transitions=4,
    )
    loop_res = loop_runner.run({})
    assert loop_res.final_node == "FAILED"
    assert loop_res.state["last_error"] == "max_transitions_exceeded"
