from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal


class LoopTerminationReason(StrEnum):
    """Structured termination reasons for BoundedAgentLoop."""

    COMPLETED = "COMPLETED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    TOOL_ERROR_LIMIT = "TOOL_ERROR_LIMIT"


class BudgetExceededError(Exception):
    """Raised internally or by callers when LoopBudget.charge exceeds limits."""

    def __init__(self, reason: LoopTerminationReason) -> None:
        self.reason = reason
        super().__init__(reason.value)


@dataclass
class LoopBudget:
    """Shared step, token, and Decimal USD budget for an agent loop."""

    max_steps: int
    max_tokens: int
    max_usd: Decimal
    steps_used: int = 0
    tokens_used: int = 0
    usd_spent: Decimal = Decimal("0")

    def can_afford(
        self,
        *,
        steps: int = 1,
        tokens: int = 0,
        usd: Decimal = Decimal("0"),
    ) -> LoopTerminationReason | None:
        """Return None if affordable, else the violated LoopTerminationReason."""
        raise NotImplementedError("Implement LoopBudget.can_afford")

    def charge(
        self,
        *,
        steps: int = 1,
        tokens: int = 0,
        usd: Decimal = Decimal("0"),
    ) -> None:
        """Atomically charge steps, tokens, and USD or raise BudgetExceededError."""
        raise NotImplementedError("Implement LoopBudget.charge")


class RepeatDetector:
    """Detects consecutive duplicate tool calls and A->B->A->B ping-pong cycles."""

    def __init__(self, *, max_consecutive_repeats: int = 2) -> None:
        self.max_consecutive_repeats = max_consecutive_repeats
        self._history: list[str] = []

    @staticmethod
    def canonical_signature(tool_name: str, args: dict[str, Any]) -> str:
        """Return a deterministic canonical string for (tool_name, args)."""
        raise NotImplementedError("Implement RepeatDetector.canonical_signature")

    def record_and_check(self, tool_name: str, args: dict[str, Any]) -> bool:
        """Record call signature and return True if a repeat or ping-pong cycle is detected."""
        raise NotImplementedError("Implement RepeatDetector.record_and_check")


@dataclass(frozen=True)
class AgentTurn:
    """Single planner decision returned to BoundedAgentLoop."""

    action: Literal["tool_call", "final_answer"]
    tool_name: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    answer: str | None = None
    tokens: int = 0
    usd: Decimal = Decimal("0")


@dataclass(frozen=True)
class LoopResult:
    """Structured outcome returned when BoundedAgentLoop terminates."""

    termination_reason: LoopTerminationReason
    final_answer: str | None
    steps_taken: int
    tokens_used: int
    usd_spent: Decimal
    trace: list[dict[str, Any]]


class BoundedAgentLoop:
    """Deterministic agent loop with shared budget, cycle detection, and graceful stop."""

    def __init__(
        self,
        *,
        budget: LoopBudget,
        detector: RepeatDetector | None = None,
        max_consecutive_errors: int = 3,
    ) -> None:
        self.budget = budget
        self.detector = detector or RepeatDetector()
        self.max_consecutive_errors = max_consecutive_errors

    def run(
        self,
        planner: Callable[[list[dict[str, Any]]], AgentTurn],
        tool_executor: Callable[[str, dict[str, Any]], Any],
    ) -> LoopResult:
        """Execute planner + tool_executor until completion or bounded termination."""
        raise NotImplementedError("Implement BoundedAgentLoop.run")
