from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TModel = TypeVar("TModel", bound=BaseModel)

HaltReason = Literal[
    "COMPLETED",
    "STEP_BUDGET_EXCEEDED",
    "TOKEN_BUDGET_EXCEEDED",
    "USD_BUDGET_EXCEEDED",
    "REPEATING_LOOP",
    "REPLAN_EXHAUSTED",
]


class ConstrainedDecodeError(ValueError):
    """Raised when raw model JSON fails constrained schema or semantic validation."""


class ToolPolicyError(PermissionError):
    """Raised when caller context or policy blocks tool execution."""


class ToolValidationError(ValueError):
    """Raised when tool arguments fail strict schema validation."""


class UnknownToolError(LookupError):
    """Raised when an unregistered tool name is invoked."""


class BudgetExceededError(RuntimeError):
    """Raised when consuming resources would exceed a configured GlobalBudget."""

    def __init__(self, reason: HaltReason) -> None:
        self.reason = reason
        super().__init__(f"Global budget exceeded: {reason}")


@dataclass(frozen=True)
class CallerContext:
    """Server-side authenticated caller context."""

    tenant_id: str
    actor_id: str
    allow_side_effects: bool = False
    approved_tools: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ToolSpec:
    """Registered tool metadata, strict Pydantic args model, and handler."""

    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Any, CallerContext], Any]
    side_effect: bool = False
    requires_approval: bool = False


class GlobalBudget(BaseModel):
    """Hard ceilings for steps, total tokens, and exact Decimal USD cost."""

    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(ge=1)
    max_tokens: int = Field(ge=1)
    max_usd: Decimal = Field(gt=Decimal("0"))


class BudgetLedger:
    """Tracks step, token, and exact Decimal USD usage against a GlobalBudget."""

    def __init__(self, budget: GlobalBudget) -> None:
        self.budget = budget
        self.steps_used = 0
        self.tokens_used = 0
        self.usd_spent = Decimal("0")

    def consume(self, steps: int, tokens: int, cost_usd: Decimal) -> None:
        cost = Decimal(str(cost_usd)) if not isinstance(cost_usd, Decimal) else cost_usd
        if steps < 0 or tokens < 0 or cost < Decimal("0"):
            raise ValueError("Budget increments must be non-negative")
        if self.steps_used + steps > self.budget.max_steps:
            raise BudgetExceededError("STEP_BUDGET_EXCEEDED")
        if self.tokens_used + tokens > self.budget.max_tokens:
            raise BudgetExceededError("TOKEN_BUDGET_EXCEEDED")
        if self.usd_spent + cost > self.budget.max_usd:
            raise BudgetExceededError("USD_BUDGET_EXCEEDED")
        self.steps_used += steps
        self.tokens_used += tokens
        self.usd_spent += cost


def _iter_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out: list[str] = []
        for item in value.values():
            out.extend(_iter_strings(item))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            out.extend(_iter_strings(item))
        return out
    return []


class ConstrainedOutputValidator:
    """Validates raw JSON output against a strict Pydantic model and semantic blocklist."""

    @staticmethod
    def validate_json(
        raw_text: str,
        schema_model: type[TModel],
        blocked_patterns: tuple[str, ...] = (),
    ) -> TModel:
        if schema_model.model_config.get("extra") != "forbid":
            raise ConstrainedDecodeError("Target schema_model must set ConfigDict(extra='forbid')")
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ConstrainedDecodeError(f"Malformed JSON output: {exc}") from exc

        try:
            validated = schema_model.model_validate(parsed)
        except ValidationError as exc:
            raise ConstrainedDecodeError(f"Schema validation failed: {exc}") from exc

        if blocked_patterns:
            lowered_patterns = tuple(p.lower() for p in blocked_patterns)
            for text in _iter_strings(validated.model_dump()):
                lowered = text.lower()
                for pattern in lowered_patterns:
                    if pattern in lowered:
                        raise ConstrainedDecodeError(f"Blocked semantic pattern detected: {pattern}")
        return validated


@dataclass
class StrictToolRegistry:
    """Registry enforcing extra='forbid' schemas, policy modes, and tenant scoping."""

    _tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(self, spec: ToolSpec) -> None:
        if spec.args_model.model_config.get("extra") != "forbid":
            raise ValueError(f"Tool '{spec.name}' args_model must set ConfigDict(extra='forbid')")
        self._tools[spec.name] = spec

    def list_tools(self, *, read_only: bool = False) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        for spec in self._tools.values():
            if read_only and spec.side_effect:
                continue
            tools.append(
                {
                    "name": spec.name,
                    "description": spec.description,
                    "side_effect": spec.side_effect,
                    "requires_approval": spec.requires_approval,
                    "input_schema": spec.args_model.model_json_schema(),
                }
            )
        return tools

    def invoke(self, name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any:
        if not ctx.tenant_id.strip():
            raise ToolPolicyError("Authenticated tenant_id is required")

        spec = self._tools.get(name)
        if spec is None:
            raise UnknownToolError(f"Unknown tool: {name}")

        if not isinstance(raw_args, dict):
            raise ToolValidationError("Tool arguments must be a dictionary")

        if "tenant_id" in raw_args or "actor_id" in raw_args:
            raise ToolPolicyError("Identity fields cannot be supplied in tool arguments")

        try:
            validated = spec.args_model.model_validate(raw_args)
        except ValidationError as exc:
            raise ToolValidationError(str(exc)) from exc

        if spec.side_effect and not ctx.allow_side_effects:
            raise ToolPolicyError(f"Tool '{spec.name}' is disabled in read-only mode")

        if spec.requires_approval and spec.name not in ctx.approved_tools:
            raise ToolPolicyError(f"Tool '{spec.name}' requires explicit approval")

        return spec.handler(validated, ctx)


@dataclass(frozen=True)
class ObservationEntry:
    step: int
    tool_name: str
    text: str


class AgentMemory:
    """Bounded working memory with observation trimming/compaction and tenant-scoped episodic facts."""

    def __init__(self, *, max_entries: int = 4, max_obs_chars: int = 120) -> None:
        self.max_entries = max_entries
        self.max_obs_chars = max_obs_chars
        self.observations: list[ObservationEntry] = []
        self.compacted_summary: str = ""
        self._facts: dict[str, dict[str, str]] = {}

    def record_observation(self, step: int, tool_name: str, text: str) -> None:
        trimmed = text if len(text) <= self.max_obs_chars else f"{text[: self.max_obs_chars]}...[truncated]"
        self.observations.append(ObservationEntry(step=step, tool_name=tool_name, text=trimmed))
        while len(self.observations) > self.max_entries:
            oldest = self.observations.pop(0)
            snippet = f"[{oldest.step}:{oldest.tool_name}] {oldest.text}"
            self.compacted_summary = (
                f"{self.compacted_summary}\n{snippet}".strip()
                if self.compacted_summary
                else snippet
            )

    def remember_fact(self, tenant_id: str, key: str, value: str) -> None:
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        self._facts.setdefault(tenant_id, {})[key] = value

    def recall_facts(self, tenant_id: str) -> dict[str, str]:
        return dict(self._facts.get(tenant_id, {}))


class ReactDecision(BaseModel):
    """Structured decision emitted at each ReAct step."""

    model_config = ConfigDict(extra="forbid")

    done: bool = False
    tool_name: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    final_answer: str | None = None
    tokens_used: int = Field(default=0, ge=0)
    cost_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class PlanStep(BaseModel):
    """Single planned tool step for Plan-and-Execute."""

    model_config = ConfigDict(extra="forbid")

    tool_name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ExecutionPlan(BaseModel):
    """Upfront plan emitted by a Planner."""

    model_config = ConfigDict(extra="forbid")

    steps: list[PlanStep] = Field(min_length=1)
    tokens_used: int = Field(default=0, ge=0)
    cost_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class ReactModel(Protocol):
    def next_decision(self, goal: str, memory: AgentMemory, step: int) -> str: ...


class PlannerModel(Protocol):
    def create_plan(self, goal: str) -> str: ...
    def replan(self, goal: str, failed_step: PlanStep, error: str) -> str: ...


@dataclass(frozen=True)
class LoopRunResult:
    status: Literal["COMPLETED", "HALTED"]
    halt_reason: HaltReason
    final_answer: str | None
    steps_used: int
    tokens_used: int
    usd_spent: Decimal
    replans_used: int = 0


class AgentLoopRunner:
    """Executes bounded ReAct and Plan-and-Execute loops with memory and GlobalBudget."""

    def __init__(
        self,
        registry: StrictToolRegistry,
        budget: GlobalBudget,
        memory: AgentMemory | None = None,
    ) -> None:
        self.registry = registry
        self.budget = budget
        self.memory = memory or AgentMemory()

    def _halted(self, reason: HaltReason, ledger: BudgetLedger, *, replans_used: int = 0) -> LoopRunResult:
        return LoopRunResult(
            status="HALTED",
            halt_reason=reason,
            final_answer=None,
            steps_used=ledger.steps_used,
            tokens_used=ledger.tokens_used,
            usd_spent=ledger.usd_spent,
            replans_used=replans_used,
        )

    def run_react(self, goal: str, model: ReactModel, ctx: CallerContext) -> LoopRunResult:
        ledger = BudgetLedger(self.budget)
        last_call: tuple[str, str] | None = None

        while True:
            next_step = ledger.steps_used + 1
            raw_decision = model.next_decision(goal, self.memory, next_step)
            decision = ConstrainedOutputValidator.validate_json(raw_decision, ReactDecision)

            try:
                ledger.consume(1, decision.tokens_used, decision.cost_usd)
            except BudgetExceededError as exc:
                return self._halted(exc.reason, ledger)

            if decision.done:
                return LoopRunResult(
                    status="COMPLETED",
                    halt_reason="COMPLETED",
                    final_answer=decision.final_answer or "",
                    steps_used=ledger.steps_used,
                    tokens_used=ledger.tokens_used,
                    usd_spent=ledger.usd_spent,
                )

            if not decision.tool_name:
                raise ConstrainedDecodeError("ReactDecision with done=False must specify tool_name")

            call_sig = (decision.tool_name, json.dumps(decision.arguments, sort_keys=True))
            if call_sig == last_call:
                self.memory.record_observation(
                    ledger.steps_used,
                    decision.tool_name,
                    "DUPLICATE_TOOL_CALL: repeated identical arguments",
                )
                return self._halted("REPEATING_LOOP", ledger)
            last_call = call_sig

            try:
                result = self.registry.invoke(decision.tool_name, decision.arguments, ctx)
                self.memory.record_observation(ledger.steps_used, decision.tool_name, str(result))
            except Exception as exc:
                self.memory.record_observation(ledger.steps_used, decision.tool_name, f"ERROR: {exc}")

    def run_plan_execute(
        self,
        goal: str,
        planner: PlannerModel,
        ctx: CallerContext,
        *,
        max_replans: int = 1,
    ) -> LoopRunResult:
        ledger = BudgetLedger(self.budget)
        plan = ConstrainedOutputValidator.validate_json(planner.create_plan(goal), ExecutionPlan)
        try:
            ledger.consume(0, plan.tokens_used, plan.cost_usd)
        except BudgetExceededError as exc:
            return self._halted(exc.reason, ledger)

        replans_used = 0
        idx = 0
        last_result: Any = None

        while idx < len(plan.steps):
            step_spec = plan.steps[idx]
            try:
                ledger.consume(1, 0, Decimal("0"))
            except BudgetExceededError as exc:
                return self._halted(exc.reason, ledger, replans_used=replans_used)

            try:
                last_result = self.registry.invoke(step_spec.tool_name, step_spec.arguments, ctx)
                self.memory.record_observation(ledger.steps_used, step_spec.tool_name, str(last_result))
                idx += 1
            except Exception as exc:
                self.memory.record_observation(ledger.steps_used, step_spec.tool_name, f"ERROR: {exc}")
                if replans_used >= max_replans:
                    return self._halted("REPLAN_EXHAUSTED", ledger, replans_used=replans_used)

                new_plan = ConstrainedOutputValidator.validate_json(
                    planner.replan(goal, step_spec, str(exc)),
                    ExecutionPlan,
                )
                replans_used += 1
                try:
                    ledger.consume(0, new_plan.tokens_used, new_plan.cost_usd)
                except BudgetExceededError as budget_exc:
                    return self._halted(budget_exc.reason, ledger, replans_used=replans_used)

                if new_plan.steps == plan.steps:
                    return self._halted("REPLAN_EXHAUSTED", ledger, replans_used=replans_used)
                plan = new_plan
                idx = 0

        return LoopRunResult(
            status="COMPLETED",
            halt_reason="COMPLETED",
            final_answer=str(last_result) if last_result is not None else "",
            steps_used=ledger.steps_used,
            tokens_used=ledger.tokens_used,
            usd_spent=ledger.usd_spent,
            replans_used=replans_used,
        )
