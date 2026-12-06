from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any


class HarnessDeniedError(Exception):
    """Raised when a PreToolUse hook or unknown tool blocks execution."""


@dataclass(frozen=True)
class HookResult:
    allowed: bool
    reason: str = ""


@dataclass
class ExecutionBudget:
    max_steps: int
    max_usd: Decimal
    steps_used: int = 0
    usd_spent: Decimal = Decimal("0")

    def can_afford(self, *, steps: int = 1, usd: Decimal = Decimal("0")) -> bool:
        return (
            self.steps_used + steps <= self.max_steps
            and self.usd_spent + usd <= self.max_usd
        )

    def charge(self, *, steps: int = 1, usd: Decimal = Decimal("0")) -> None:
        self.steps_used += steps
        self.usd_spent += usd


@dataclass(frozen=True)
class VerifierVerdict:
    passed: bool
    reason: str
    retryable: bool = True


class AgentHarness:
    """Coding-agent harness with tool aliases, PreToolUse hooks, and ACT/VERIFY workflow."""

    def __init__(self, *, aliases: dict[str, str] | None = None) -> None:
        self.aliases: dict[str, str] = dict(aliases or {})
        self.tools: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self.pre_hooks: list[Callable[[str, dict[str, Any]], HookResult]] = []
        self.audit_log: list[dict[str, Any]] = []

    def register_tool(
        self, name: str, handler: Callable[[dict[str, Any]], Any]
    ) -> None:
        self.tools[name] = handler

    def add_pre_hook(
        self, hook: Callable[[str, dict[str, Any]], HookResult]
    ) -> None:
        self.pre_hooks.append(hook)

    def _resolve_alias(self, tool_name: str) -> str:
        seen: set[str] = set()
        current = tool_name
        while current in self.aliases:
            if current in seen:
                raise HarnessDeniedError(f"Alias cycle for '{tool_name}'")
            seen.add(current)
            current = self.aliases[current]
        return current

    def call_tool(self, tool_name: str, args: dict[str, Any]) -> Any:
        canonical = self._resolve_alias(tool_name)
        if canonical not in self.tools:
            raise HarnessDeniedError(f"Unknown tool '{canonical}'")

        for hook in self.pre_hooks:
            decision = hook(canonical, dict(args))
            if not decision.allowed:
                self.audit_log.append(
                    {"tool": canonical, "status": "denied", "reason": decision.reason}
                )
                raise HarnessDeniedError(decision.reason or "denied by hook")

        output = self.tools[canonical](dict(args))
        self.audit_log.append({"tool": canonical, "status": "ok"})
        return output

    def run_workflow(
        self,
        *,
        initial_state: dict[str, Any],
        act_fn: Callable[[dict[str, Any]], dict[str, Any]],
        verify_fn: Callable[[dict[str, Any]], VerifierVerdict],
        budget: ExecutionBudget,
        step_usd: Decimal = Decimal("0.01"),
        max_retries: int = 2,
    ) -> dict[str, Any]:
        state = copy.deepcopy(initial_state)
        retries_used = 0

        while True:
            if not budget.can_afford(steps=1, usd=step_usd):
                return {
                    "status": "BUDGET_EXHAUSTED",
                    "state": copy.deepcopy(state),
                    "retries_used": retries_used,
                    "steps_used": budget.steps_used,
                    "usd_spent": budget.usd_spent,
                }

            budget.charge(steps=1, usd=step_usd)
            state = copy.deepcopy(act_fn(copy.deepcopy(state)))
            verdict = verify_fn(copy.deepcopy(state))

            if verdict.passed:
                return {
                    "status": "DONE",
                    "state": copy.deepcopy(state),
                    "retries_used": retries_used,
                    "steps_used": budget.steps_used,
                    "usd_spent": budget.usd_spent,
                }

            if not verdict.retryable:
                return {
                    "status": "FAILED",
                    "state": copy.deepcopy(state),
                    "retries_used": retries_used,
                    "steps_used": budget.steps_used,
                    "usd_spent": budget.usd_spent,
                }

            if retries_used >= max_retries:
                return {
                    "status": "MAX_RETRIES_EXCEEDED",
                    "state": copy.deepcopy(state),
                    "retries_used": retries_used,
                    "steps_used": budget.steps_used,
                    "usd_spent": budget.usd_spent,
                }

            retries_used += 1
