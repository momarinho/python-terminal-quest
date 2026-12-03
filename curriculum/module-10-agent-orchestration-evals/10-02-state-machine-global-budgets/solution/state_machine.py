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
        cost = Decimal(str(cost_usd)) if not isinstance(cost_usd, Decimal) else cost_usd
        if steps < 0 or tokens < 0 or cost < Decimal("0"):
            raise ValueError("Budget increments must be non-negative")
        if self.steps_used + steps > self.budget.max_steps:
            return "STEP_BUDGET_EXCEEDED"
        if self.tokens_used + tokens > self.budget.max_tokens:
            return "TOKEN_BUDGET_EXCEEDED"
        if self.usd_spent + cost > self.budget.max_usd:
            return "USD_BUDGET_EXCEEDED"
        return None

    def consume(self, steps: int, tokens: int, cost_usd: Decimal) -> None:
        cost = Decimal(str(cost_usd)) if not isinstance(cost_usd, Decimal) else cost_usd
        breach = self.can_afford(steps, tokens, cost)
        if breach is not None:
            raise BudgetExceededError(breach)
        self.steps_used += steps
        self.tokens_used += tokens
        self.usd_spent += cost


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
        allowed = ALLOWED_TRANSITIONS[self.phase]
        if to_phase not in allowed:
            raise InvalidTransitionError(
                f"Illegal transition {self.phase} -> {to_phase}"
            )
        self.history.append(
            TransitionRecord(
                step=self.ledger.steps_used,
                from_phase=self.phase,
                to_phase=to_phase,
                summary=summary,
                tokens_used=tokens_used,
                cost_usd=cost_usd,
            )
        )
        self.phase = to_phase

    def _dispatch(self, context: dict[str, str], step: int) -> PhaseOutput:
        if self.phase == "PLAN":
            return self.handler.on_plan(context, step)
        if self.phase == "ACT":
            return self.handler.on_act(context, step)
        if self.phase == "VERIFY":
            return self.handler.on_verify(context, step)
        raise InvalidTransitionError(f"Cannot dispatch in terminal phase {self.phase}")

    def run(self, goal: str, *, max_verify_cycles: int = 3) -> RunResult:
        if max_verify_cycles < 1:
            raise ValueError("max_verify_cycles must be >= 1")
        context: dict[str, str] = {"goal": goal}
        verify_failures = 0
        halt_reason: HaltReason = "COMPLETED"

        while self.phase not in ("DONE", "HALTED"):
            step_breach = self.ledger.can_afford(steps=1, tokens=0, cost_usd=Decimal("0"))
            if step_breach is not None:
                halt_reason = step_breach
                self.transition("HALTED", summary=f"Halted: {step_breach}")
                break

            step_num = self.ledger.steps_used + 1
            out = self._dispatch(context, step_num)
            cost = Decimal(str(out.cost_usd)) if not isinstance(out.cost_usd, Decimal) else out.cost_usd

            try:
                self.ledger.consume(steps=1, tokens=out.tokens_used, cost_usd=cost)
            except BudgetExceededError as exc:
                halt_reason = exc.reason
                self.transition(
                    "HALTED",
                    summary=f"Halted: {exc.reason}",
                    tokens_used=0,
                    cost_usd=Decimal("0"),
                )
                break

            if out.next_phase not in ALLOWED_TRANSITIONS[self.phase]:
                raise InvalidTransitionError(
                    f"Handler proposed illegal transition {self.phase} -> {out.next_phase}"
                )

            context[f"last_{self.phase.lower()}"] = out.summary

            if self.phase == "VERIFY" and out.next_phase == "PLAN":
                verify_failures += 1
                if verify_failures >= max_verify_cycles:
                    halt_reason = "VERIFICATION_EXHAUSTED"
                    self.transition(
                        "HALTED",
                        summary=f"Verification failed {verify_failures} times",
                        tokens_used=out.tokens_used,
                        cost_usd=cost,
                    )
                    break

            self.transition(
                out.next_phase,
                summary=out.summary,
                tokens_used=out.tokens_used,
                cost_usd=cost,
            )
            if self.phase == "DONE":
                halt_reason = "COMPLETED"
                break

        return RunResult(
            final_phase=self.phase,
            halt_reason=halt_reason,
            steps_used=self.ledger.steps_used,
            tokens_used=self.ledger.tokens_used,
            usd_spent=self.ledger.usd_spent,
            remaining_steps=self.ledger.remaining_steps,
            remaining_tokens=self.ledger.remaining_tokens,
            remaining_usd=self.ledger.remaining_usd,
            history=tuple(self.history),
        )
