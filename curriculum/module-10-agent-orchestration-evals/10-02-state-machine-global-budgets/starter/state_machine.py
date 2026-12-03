from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

AgentPhase = Literal["PLAN", "ACT", "VERIFY", "DONE", "HALTED"]
HaltReason = Literal[
    "COMPLETED",
    "STEP_BUDGET_EXCEEDED",
    "TOKEN_BUDGET_EXCEEDED",
    "USD_BUDGET_EXCEEDED",
    "VERIFICATION_EXHAUSTED",
]

ALLOWED_TRANSITIONS: dict[AgentPhase, frozenset[AgentPhase]] = {
    "PLAN": frozenset({"ACT", "DONE", "HALTED"}),
    "ACT": frozenset({"VERIFY", "HALTED"}),
    "VERIFY": frozenset({"PLAN", "DONE", "HALTED"}),
    "DONE": frozenset(),
    "HALTED": frozenset(),
}


class InvalidTransitionError(RuntimeError):
    """Raised when attempting an illegal state transition."""


class BudgetExceededError(RuntimeError):
    """Raised when consuming resources would exceed a configured global budget."""

    def __init__(self, reason: HaltReason) -> None:
        self.reason = reason
        super().__init__(f"Global budget exceeded: {reason}")


class GlobalBudget(BaseModel):
    """Hard ceilings for steps, total tokens, and USD cost."""

    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(ge=1)
    max_tokens: int = Field(ge=1)
    max_usd: Decimal = Field(gt=Decimal("0"))


@dataclass(frozen=True)
class PhaseOutput:
    next_phase: AgentPhase
    summary: str
    tokens_used: int = 0
    cost_usd: Decimal = Decimal("0")


@dataclass(frozen=True)
class TransitionRecord:
    step: int
    from_phase: AgentPhase
    to_phase: AgentPhase
    summary: str
    tokens_used: int
    cost_usd: Decimal


@dataclass(frozen=True)
class RunResult:
    final_phase: AgentPhase
    halt_reason: HaltReason
    steps_used: int
    tokens_used: int
    usd_spent: Decimal
    remaining_steps: int
    remaining_tokens: int
    remaining_usd: Decimal
    history: tuple[TransitionRecord, ...]


class PhaseHandler(Protocol):
    def on_plan(self, context: dict[str, str], step: int) -> PhaseOutput: ...
    def on_act(self, context: dict[str, str], step: int) -> PhaseOutput: ...
    def on_verify(self, context: dict[str, str], step: int) -> PhaseOutput: ...


class BudgetLedger:
    """Tracks step, token, and exact Decimal USD usage against a GlobalBudget."""

    def __init__(self, budget: GlobalBudget) -> None:
        self.budget = budget
        self.steps_used = 0
        self.tokens_used = 0
        self.usd_spent = Decimal("0")

    @property
    def remaining_steps(self) -> int:
        return self.budget.max_steps - self.steps_used

    @property
    def remaining_tokens(self) -> int:
        return self.budget.max_tokens - self.tokens_used

    @property
    def remaining_usd(self) -> Decimal:
        return self.budget.max_usd - self.usd_spent

    def can_afford(self, steps: int, tokens: int, cost_usd: Decimal) -> HaltReason | None:
        # TODO: Validate non-negative inputs and check step, token, and USD ceilings.
        raise NotImplementedError("TODO: BudgetLedger.can_afford")

    def consume(self, steps: int, tokens: int, cost_usd: Decimal) -> None:
        # TODO: Check can_afford(); raise BudgetExceededError without mutating counters on breach.
        raise NotImplementedError("TODO: BudgetLedger.consume")


class AgentStateMachine:
    """Deterministic PLAN -> ACT -> VERIFY -> DONE state machine with budget guards."""

    def __init__(self, budget: GlobalBudget, handler: PhaseHandler) -> None:
        self.ledger = BudgetLedger(budget)
        self.handler = handler
        self.phase: AgentPhase = "PLAN"
        self.history: list[TransitionRecord] = []

    def transition(
        self,
        to_phase: AgentPhase,
        summary: str = "",
        tokens_used: int = 0,
        cost_usd: Decimal = Decimal("0"),
    ) -> None:
        # TODO: Enforce ALLOWED_TRANSITIONS, append TransitionRecord, and update self.phase.
        raise NotImplementedError("TODO: AgentStateMachine.transition")

    def run(self, goal: str, *, max_verify_cycles: int = 3) -> RunResult:
        # TODO: Drive PLAN -> ACT -> VERIFY -> DONE with atomic budget checks and verify cap.
        raise NotImplementedError("TODO: AgentStateMachine.run")
