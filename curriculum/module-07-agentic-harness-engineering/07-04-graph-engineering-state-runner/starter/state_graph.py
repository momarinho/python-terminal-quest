from __future__ import annotations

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

    def run(self, initial_state: dict[str, Any]) -> GraphResult:
        """Execute the state graph from PLAN until DONE or FAILED."""
        raise NotImplementedError("Implement StateGraphRunner.run")
