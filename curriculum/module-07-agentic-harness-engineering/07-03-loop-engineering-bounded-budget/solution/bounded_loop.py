from __future__ import annotations

import json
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
        if self.steps_used + steps > self.max_steps:
            return LoopTerminationReason.MAX_STEPS_EXCEEDED
        if self.tokens_used + tokens > self.max_tokens:
            return LoopTerminationReason.BUDGET_EXHAUSTED
        if self.usd_spent + usd > self.max_usd:
            return LoopTerminationReason.BUDGET_EXHAUSTED
        return None

    def charge(
        self,
        *,
        steps: int = 1,
        tokens: int = 0,
        usd: Decimal = Decimal("0"),
    ) -> None:
        """Atomically charge steps, tokens, and USD or raise BudgetExceededError."""
        violation = self.can_afford(steps=steps, tokens=tokens, usd=usd)
        if violation is not None:
            raise BudgetExceededError(violation)
        self.steps_used += steps
        self.tokens_used += tokens
        self.usd_spent += usd


class RepeatDetector:
    """Detects consecutive duplicate tool calls and A->B->A->B ping-pong cycles."""

    def __init__(self, *, max_consecutive_repeats: int = 2) -> None:
        self.max_consecutive_repeats = max_consecutive_repeats
        self._history: list[str] = []

    @staticmethod
    def canonical_signature(tool_name: str, args: dict[str, Any]) -> str:
        """Return a deterministic canonical string for (tool_name, args)."""
        serialized = json.dumps(args, sort_keys=True, separators=(",", ":"))
        return f"{tool_name}:{serialized}"

    def record_and_check(self, tool_name: str, args: dict[str, Any]) -> bool:
        """Record call signature and return True if a repeat or ping-pong cycle is detected."""
        sig = self.canonical_signature(tool_name, args)
        self._history.append(sig)

        needed = self.max_consecutive_repeats + 1
        if len(self._history) >= needed and len(set(self._history[-needed:])) == 1:
            return True

        if len(self._history) >= 4:
            a, b, c, d = self._history[-4:]
            if a == c and b == d and a != b:
                return True

        return False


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

    def _result(
        self,
        reason: LoopTerminationReason,
        final_answer: str | None,
        trace: list[dict[str, Any]],
    ) -> LoopResult:
        return LoopResult(
            termination_reason=reason,
            final_answer=final_answer,
            steps_taken=self.budget.steps_used,
            tokens_used=self.budget.tokens_used,
            usd_spent=self.budget.usd_spent,
            trace=list(trace),
        )

    def run(
        self,
        planner: Callable[[list[dict[str, Any]]], AgentTurn],
        tool_executor: Callable[[str, dict[str, Any]], Any],
    ) -> LoopResult:
        """Execute planner + tool_executor until completion or bounded termination."""
        trace: list[dict[str, Any]] = []
        consecutive_errors = 0

        while True:
            pre_check = self.budget.can_afford(steps=1)
            if pre_check is not None:
                trace.append({"event": "stopped", "reason": pre_check.value})
                return self._result(pre_check, None, trace)

            turn = planner(list(trace))
            turn_check = self.budget.can_afford(
                steps=1,
                tokens=turn.tokens,
                usd=turn.usd,
            )
            if turn_check is not None:
                trace.append({"event": "stopped", "reason": turn_check.value})
                return self._result(turn_check, None, trace)

            self.budget.charge(steps=1, tokens=turn.tokens, usd=turn.usd)

            if turn.action == "final_answer":
                trace.append({"event": "final_answer", "answer": turn.answer})
                return self._result(
                    LoopTerminationReason.COMPLETED,
                    turn.answer,
                    trace,
                )

            tool_name = turn.tool_name or ""
            if self.detector.record_and_check(tool_name, turn.args):
                trace.append(
                    {
                        "event": "cycle_detected",
                        "tool": tool_name,
                        "args": dict(turn.args),
                    }
                )
                return self._result(
                    LoopTerminationReason.CYCLE_DETECTED,
                    None,
                    trace,
                )

            try:
                output = tool_executor(tool_name, dict(turn.args))
                consecutive_errors = 0
                trace.append(
                    {
                        "event": "tool_result",
                        "tool": tool_name,
                        "args": dict(turn.args),
                        "output": output,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                consecutive_errors += 1
                trace.append(
                    {
                        "event": "tool_error",
                        "tool": tool_name,
                        "error": str(exc),
                    }
                )
                if consecutive_errors >= self.max_consecutive_errors:
                    return self._result(
                        LoopTerminationReason.TOOL_ERROR_LIMIT,
                        None,
                        trace,
                    )
