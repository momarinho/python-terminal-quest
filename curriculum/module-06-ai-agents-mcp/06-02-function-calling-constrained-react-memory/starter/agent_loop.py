from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field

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
        """Consume budget or raise BudgetExceededError with the specific HaltReason."""
        raise NotImplementedError("Implement BudgetLedger.consume")


class ConstrainedOutputValidator:
    """Validates raw JSON output against a strict Pydantic model and semantic blocklist."""

    @staticmethod
    def validate_json(
        raw_text: str,
        schema_model: type[TModel],
        blocked_patterns: tuple[str, ...] = (),
    ) -> TModel:
        """Parse raw_text as JSON, validate schema_model (extra='forbid'), and reject blocked_patterns.

        Raises ConstrainedDecodeError on invalid JSON, ValidationError, or blocked pattern match.
        """
        raise NotImplementedError("Implement ConstrainedOutputValidator.validate_json")


@dataclass
class StrictToolRegistry:
    """Registry enforcing extra='forbid' schemas, policy modes, and tenant scoping."""

    _tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(self, spec: ToolSpec) -> None:
        """Register ToolSpec; raise ValueError if args_model does not set extra='forbid'."""
        raise NotImplementedError("Implement StrictToolRegistry.register")

    def list_tools(self, *, read_only: bool = False) -> list[dict[str, Any]]:
        """Return tool descriptors; omit side_effect=True tools when read_only=True."""
        raise NotImplementedError("Implement StrictToolRegistry.list_tools")

    def invoke(self, name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any:
        """Validate caller context, reject tenant_id/actor_id overrides, validate args, and run handler."""
        raise NotImplementedError("Implement StrictToolRegistry.invoke")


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
        """Trim text to max_obs_chars (append '...[truncated]') and compact oldest if > max_entries."""
        raise NotImplementedError("Implement AgentMemory.record_observation")

    def remember_fact(self, tenant_id: str, key: str, value: str) -> None:
        """Store an episodic fact scoped to tenant_id."""
        raise NotImplementedError("Implement AgentMemory.remember_fact")

    def recall_facts(self, tenant_id: str) -> dict[str, str]:
        """Return a copy of episodic facts for tenant_id."""
        raise NotImplementedError("Implement AgentMemory.recall_facts")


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

    def run_react(self, goal: str, model: ReactModel, ctx: CallerContext) -> LoopRunResult:
        """Run Think->Act->Observe loop; halt with 'REPEATING_LOOP' on consecutive duplicate (tool, args)."""
        raise NotImplementedError("Implement AgentLoopRunner.run_react")

    def run_plan_execute(
        self,
        goal: str,
        planner: PlannerModel,
        ctx: CallerContext,
        *,
        max_replans: int = 1,
    ) -> LoopRunResult:
        """Run Plan-and-Execute with bounded replanning; halt with 'REPLAN_EXHAUSTED' on limit or unchanged plan."""
        raise NotImplementedError("Implement AgentLoopRunner.run_plan_execute")
