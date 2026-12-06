from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class VerificationVerdict:
    """Outcome emitted by the independent VERIFY node."""

    passed: bool
    reason: str
    retryable: bool = True


@dataclass(frozen=True)
class StateSnapshot:
    """Immutable-by-copy snapshot recorded on each graph node transition."""

    step_index: int
    node: str
    state: dict[str, Any]
    next_node: str


@dataclass(frozen=True)
class GraphResult:
    """Terminal result of running StateGraphRunner."""

    final_node: Literal["DONE", "FAILED"]
    state: dict[str, Any]
    snapshots: list[StateSnapshot]
    retries_used: int
    transitions: int


class StateGraphRunner:
    """Deterministic PLAN -> ACT -> VERIFY -> RETRY/DONE state-graph runtime."""

    def __init__(
        self,
        *,
        plan_fn: Callable[[dict[str, Any]], dict[str, Any]],
        act_fn: Callable[[dict[str, Any]], dict[str, Any]],
        verify_fn: Callable[[dict[str, Any]], VerificationVerdict],
        retry_fn: Callable[[dict[str, Any], VerificationVerdict], dict[str, Any]] | None = None,
        edge_guards: dict[tuple[str, str], Callable[[dict[str, Any]], bool]] | None = None,
        max_retries: int = 2,
        max_transitions: int = 20,
    ) -> None:
        self.plan_fn = plan_fn
        self.act_fn = act_fn
        self.verify_fn = verify_fn
        self.retry_fn = retry_fn
        self.edge_guards = dict(edge_guards or {})
        self.max_retries = max_retries
        self.max_transitions = max_transitions

    def _guard_allows(self, src: str, dst: str, state: dict[str, Any]) -> bool:
        guard = self.edge_guards.get((src, dst))
        if guard is None:
            return True
        return bool(guard(copy.deepcopy(state)))

    def run(self, initial_state: dict[str, Any]) -> GraphResult:
        """Execute the state graph from PLAN until DONE or FAILED."""
        state = copy.deepcopy(initial_state)
        snapshots: list[StateSnapshot] = []
        retries_used = 0
        transitions = 0
        current_node = "PLAN"
        last_verdict: VerificationVerdict | None = None

        while True:
            if transitions >= self.max_transitions:
                state["last_error"] = "max_transitions_exceeded"
                snapshots.append(
                    StateSnapshot(
                        step_index=transitions,
                        node=current_node,
                        state=copy.deepcopy(state),
                        next_node="FAILED",
                    )
                )
                return GraphResult(
                    final_node="FAILED",
                    state=copy.deepcopy(state),
                    snapshots=snapshots,
                    retries_used=retries_used,
                    transitions=transitions,
                )

            if current_node == "PLAN":
                state = copy.deepcopy(self.plan_fn(copy.deepcopy(state)))
                next_node = "ACT"
            elif current_node == "ACT":
                state = copy.deepcopy(self.act_fn(copy.deepcopy(state)))
                next_node = "VERIFY"
            elif current_node == "VERIFY":
                verdict = self.verify_fn(copy.deepcopy(state))
                last_verdict = verdict
                state["verification"] = {
                    "passed": verdict.passed,
                    "reason": verdict.reason,
                    "retryable": verdict.retryable,
                }
                if verdict.passed:
                    next_node = "DONE"
                elif verdict.retryable and retries_used < self.max_retries:
                    next_node = "RETRY"
                else:
                    next_node = "FAILED"
            elif current_node == "RETRY":
                retries_used += 1
                if self.retry_fn is not None and last_verdict is not None:
                    state = copy.deepcopy(
                        self.retry_fn(copy.deepcopy(state), last_verdict)
                    )
                next_node = "ACT"
            else:
                state["last_error"] = f"unknown_node:{current_node}"
                return GraphResult(
                    final_node="FAILED",
                    state=copy.deepcopy(state),
                    snapshots=snapshots,
                    retries_used=retries_used,
                    transitions=transitions,
                )

            if not self._guard_allows(current_node, next_node, state):
                state["last_error"] = f"edge_guard_blocked:{current_node}->{next_node}"
                snapshots.append(
                    StateSnapshot(
                        step_index=transitions,
                        node=current_node,
                        state=copy.deepcopy(state),
                        next_node="FAILED",
                    )
                )
                transitions += 1
                return GraphResult(
                    final_node="FAILED",
                    state=copy.deepcopy(state),
                    snapshots=snapshots,
                    retries_used=retries_used,
                    transitions=transitions,
                )

            snapshots.append(
                StateSnapshot(
                    step_index=transitions,
                    node=current_node,
                    state=copy.deepcopy(state),
                    next_node=next_node,
                )
            )
            transitions += 1

            if next_node in ("DONE", "FAILED"):
                return GraphResult(
                    final_node=next_node,  # type: ignore[arg-type]
                    state=copy.deepcopy(state),
                    snapshots=snapshots,
                    retries_used=retries_used,
                    transitions=transitions,
                )

            current_node = next_node
