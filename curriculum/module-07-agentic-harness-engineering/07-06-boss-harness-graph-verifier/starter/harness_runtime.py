from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal


class HarnessPolicyError(Exception):
    """Raised when a harness permission, alias, or hook policy blocks execution."""


@dataclass(frozen=True)
class HookDecision:
    action: Literal["allow", "deny", "rewrite"]
    reason: str = ""
    rewritten_args: dict[str, Any] | None = None


PreToolHook = Callable[[str, dict[str, Any]], HookDecision]
PostToolHook = Callable[[str, dict[str, Any], Any], Any]


@dataclass(frozen=True)
class PathPolicy:
    allowed_roots: tuple[Path, ...]
    denied_patterns: tuple[str, ...] = (".env", ".git", "id_rsa")

    def validate(self, raw_path: str) -> Path:
        raise NotImplementedError("Implement PathPolicy.validate")


@dataclass(frozen=True)
class CommandPolicy:
    allowed_commands: frozenset[str]
    denied_tokens: tuple[str, ...] = (
        "&&",
        "||",
        ";",
        "|",
        ">",
        "<",
        "`",
        "$(",
        "rm ",
        "sudo",
    )

    def validate(self, command: str) -> list[str]:
        raise NotImplementedError("Implement CommandPolicy.validate")


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    triggers: tuple[str, ...]
    instructions: str
    scripts: dict[str, str] = field(default_factory=dict)


class SkillCatalog:
    def __init__(self) -> None:
        self._skills: dict[str, SkillSpec] = {}

    def register(self, skill: SkillSpec) -> None:
        self._skills[skill.name] = skill

    def list_catalog(self) -> list[dict[str, Any]]:
        raise NotImplementedError("Implement SkillCatalog.list_catalog")

    def load_skill(self, name: str) -> dict[str, Any]:
        raise NotImplementedError("Implement SkillCatalog.load_skill")

    def load_script(self, skill_name: str, script_name: str) -> str:
        raise NotImplementedError("Implement SkillCatalog.load_script")


class RuntimeTerminationReason(StrEnum):
    DONE = "DONE"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    EDGE_GUARD_BLOCKED = "EDGE_GUARD_BLOCKED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    POLICY_DENIED = "POLICY_DENIED"


@dataclass
class RuntimeBudget:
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
    ) -> RuntimeTerminationReason | None:
        raise NotImplementedError("Implement RuntimeBudget.can_afford")

    def charge(
        self,
        *,
        steps: int = 1,
        tokens: int = 0,
        usd: Decimal = Decimal("0"),
    ) -> None:
        raise NotImplementedError("Implement RuntimeBudget.charge")


class CycleDetector:
    def __init__(self, *, max_consecutive_repeats: int = 2) -> None:
        self.max_consecutive_repeats = max_consecutive_repeats
        self._history: list[str] = []

    def record_and_check(self, canonical_tool: str, args: dict[str, Any]) -> bool:
        raise NotImplementedError("Implement CycleDetector.record_and_check")


@dataclass(frozen=True)
class ToolCallRequest:
    tool_name: str
    args: dict[str, Any]
    tokens: int = 0
    usd: Decimal = Decimal("0")


@dataclass(frozen=True)
class VerificationVerdict:
    passed: bool
    reason: str
    retryable: bool = True


@dataclass(frozen=True)
class GraphSnapshot:
    step_index: int
    node: str
    state: dict[str, Any]
    next_node: str


@dataclass(frozen=True)
class RuntimeResult:
    termination_reason: RuntimeTerminationReason
    state: dict[str, Any]
    snapshots: list[GraphSnapshot]
    audit_log: list[dict[str, Any]]
    steps_used: int
    tokens_used: int
    usd_spent: Decimal
    retries_used: int


@dataclass
class _RegisteredTool:
    name: str
    handler: Callable[[dict[str, Any]], Any]
    path_arg: str | None = None
    command_arg: str | None = None


class AgentHarnessRuntime:
    """Unified Harness, Loop, and State-Graph runtime."""

    def __init__(
        self,
        *,
        aliases: dict[str, str] | None = None,
        path_policy: PathPolicy | None = None,
        command_policy: CommandPolicy | None = None,
        skill_catalog: SkillCatalog | None = None,
    ) -> None:
        self._aliases: dict[str, str] = dict(aliases or {})
        self._path_policy = path_policy
        self._command_policy = command_policy
        self.skill_catalog = skill_catalog or SkillCatalog()
        self._tools: dict[str, _RegisteredTool] = {}
        self._pre_hooks: list[PreToolHook] = []
        self._post_hooks: list[PostToolHook] = []
        self.audit_log: list[dict[str, Any]] = []

    def register_tool(
        self,
        name: str,
        handler: Callable[[dict[str, Any]], Any],
        *,
        path_arg: str | None = None,
        command_arg: str | None = None,
    ) -> None:
        self._tools[name] = _RegisteredTool(
            name=name,
            handler=handler,
            path_arg=path_arg,
            command_arg=command_arg,
        )

    def add_pre_hook(self, hook: PreToolHook) -> None:
        self._pre_hooks.append(hook)

    def add_post_hook(self, hook: PostToolHook) -> None:
        self._post_hooks.append(hook)

    def resolve_tool_name(self, name: str) -> str:
        raise NotImplementedError("Implement AgentHarnessRuntime.resolve_tool_name")

    def execute_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("Implement AgentHarnessRuntime.execute_tool")

    def run_graph(
        self,
        *,
        initial_state: dict[str, Any],
        plan_fn: Callable[[dict[str, Any]], dict[str, Any]],
        act_fn: Callable[[dict[str, Any], Callable[[ToolCallRequest], Any]], dict[str, Any]],
        verify_fn: Callable[[dict[str, Any]], VerificationVerdict],
        budget: RuntimeBudget,
        cycle_detector: CycleDetector | None = None,
        edge_guards: dict[tuple[str, str], Callable[[dict[str, Any]], bool]] | None = None,
        max_retries: int = 2,
    ) -> RuntimeResult:
        raise NotImplementedError("Implement AgentHarnessRuntime.run_graph")
