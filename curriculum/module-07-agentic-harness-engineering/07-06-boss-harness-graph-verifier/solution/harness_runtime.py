from __future__ import annotations

import copy
import fnmatch
import json
import shlex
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
        if not raw_path or not raw_path.strip():
            raise HarnessPolicyError("Path cannot be empty")
        resolved = Path(raw_path).resolve()
        roots = [root.resolve() for root in self.allowed_roots]
        if not any(resolved.is_relative_to(root) for root in roots):
            raise HarnessPolicyError(f"Path '{resolved}' is outside allowed roots")
        for pattern in self.denied_patterns:
            if fnmatch.fnmatch(resolved.name, pattern) or any(
                fnmatch.fnmatch(part, pattern) for part in resolved.parts
            ):
                raise HarnessPolicyError(
                    f"Path '{resolved}' matches denied pattern '{pattern}'"
                )
        return resolved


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
        if not command or not command.strip():
            raise HarnessPolicyError("Command cannot be empty")
        for token in self.denied_tokens:
            if token in command:
                raise HarnessPolicyError(f"Command contains denied token '{token}'")
        try:
            parts = shlex.split(command)
        except ValueError as exc:
            raise HarnessPolicyError(f"Invalid command syntax: {exc}") from exc
        if not parts:
            raise HarnessPolicyError("Command cannot be empty")
        base_cmd = Path(parts[0]).name
        if base_cmd not in self.allowed_commands:
            raise HarnessPolicyError(f"Command '{base_cmd}' is not allowlisted")
        return parts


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
        return [
            {
                "name": s.name,
                "description": s.description,
                "triggers": list(s.triggers),
            }
            for s in self._skills.values()
        ]

    def load_skill(self, name: str) -> dict[str, Any]:
        skill = self._skills[name]
        return {
            "name": skill.name,
            "description": skill.description,
            "instructions": skill.instructions,
            "available_scripts": sorted(skill.scripts.keys()),
        }

    def load_script(self, skill_name: str, script_name: str) -> str:
        return self._skills[skill_name].scripts[script_name]


class RuntimeTerminationReason(StrEnum):
    DONE = "DONE"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    EDGE_GUARD_BLOCKED = "EDGE_GUARD_BLOCKED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    POLICY_DENIED = "POLICY_DENIED"


class _LoopStop(Exception):
    def __init__(self, reason: RuntimeTerminationReason, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(reason.value)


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
        if self.steps_used + steps > self.max_steps:
            return RuntimeTerminationReason.MAX_STEPS_EXCEEDED
        if self.tokens_used + tokens > self.max_tokens:
            return RuntimeTerminationReason.BUDGET_EXHAUSTED
        if self.usd_spent + usd > self.max_usd:
            return RuntimeTerminationReason.BUDGET_EXHAUSTED
        return None

    def charge(
        self,
        *,
        steps: int = 1,
        tokens: int = 0,
        usd: Decimal = Decimal("0"),
    ) -> None:
        violation = self.can_afford(steps=steps, tokens=tokens, usd=usd)
        if violation is not None:
            raise _LoopStop(violation, violation.value)
        self.steps_used += steps
        self.tokens_used += tokens
        self.usd_spent += usd


class CycleDetector:
    def __init__(self, *, max_consecutive_repeats: int = 2) -> None:
        self.max_consecutive_repeats = max_consecutive_repeats
        self._history: list[str] = []

    def record_and_check(self, canonical_tool: str, args: dict[str, Any]) -> bool:
        sig = f"{canonical_tool}:{json.dumps(args, sort_keys=True, separators=(',', ':'))}"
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
        seen: set[str] = set()
        current = name
        while current in self._aliases:
            if current in seen:
                raise HarnessPolicyError(f"Alias cycle detected for '{name}'")
            seen.add(current)
            current = self._aliases[current]
        if current not in self._tools:
            raise HarnessPolicyError(f"Unknown tool '{name}' (resolved '{current}')")
        return current

    def _record_audit(
        self,
        *,
        canonical: str,
        requested: str,
        args: dict[str, Any],
        status: str,
        reason: str = "",
    ) -> None:
        entry: dict[str, Any] = {
            "tool": canonical,
            "requested_tool": requested,
            "args": dict(args),
            "status": status,
        }
        if reason:
            entry["reason"] = reason
        self.audit_log.append(entry)

    def execute_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        canonical = self.resolve_tool_name(tool_name)
        tool = self._tools[canonical]
        current_args = dict(args)

        for hook in self._pre_hooks:
            decision = hook(canonical, dict(current_args))
            if decision.action == "deny":
                reason = decision.reason or "denied by PreToolUse hook"
                self._record_audit(
                    canonical=canonical,
                    requested=tool_name,
                    args=current_args,
                    status="denied",
                    reason=reason,
                )
                raise HarnessPolicyError(reason)
            if decision.action == "rewrite" and decision.rewritten_args is not None:
                current_args = dict(decision.rewritten_args)

        try:
            if tool.path_arg is not None and self._path_policy is not None:
                self._path_policy.validate(str(current_args.get(tool.path_arg, "")))
            if tool.command_arg is not None and self._command_policy is not None:
                self._command_policy.validate(str(current_args.get(tool.command_arg, "")))
        except HarnessPolicyError as exc:
            self._record_audit(
                canonical=canonical,
                requested=tool_name,
                args=current_args,
                status="denied",
                reason=str(exc),
            )
            raise

        output = tool.handler(current_args)
        for post_hook in self._post_hooks:
            output = post_hook(canonical, dict(current_args), output)

        self._record_audit(
            canonical=canonical,
            requested=tool_name,
            args=current_args,
            status="ok",
        )
        return {"tool": canonical, "output": output}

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
        state = copy.deepcopy(initial_state)
        snapshots: list[GraphSnapshot] = []
        detector = cycle_detector or CycleDetector()
        guards = dict(edge_guards or {})
        retries_used = 0
        step_index = 0
        current_node = "PLAN"

        def tool_executor(req: ToolCallRequest) -> Any:
            violation = budget.can_afford(steps=1, tokens=req.tokens, usd=req.usd)
            if violation is not None:
                raise _LoopStop(violation, violation.value)
            try:
                canonical = self.resolve_tool_name(req.tool_name)
            except HarnessPolicyError as exc:
                raise _LoopStop(RuntimeTerminationReason.POLICY_DENIED, str(exc)) from exc
            if detector.record_and_check(canonical, req.args):
                raise _LoopStop(
                    RuntimeTerminationReason.CYCLE_DETECTED,
                    f"cycle detected on {canonical}",
                )
            budget.charge(steps=1, tokens=req.tokens, usd=req.usd)
            try:
                return self.execute_tool(canonical, req.args)["output"]
            except HarnessPolicyError as exc:
                raise _LoopStop(RuntimeTerminationReason.POLICY_DENIED, str(exc)) from exc

        def make_result(reason: RuntimeTerminationReason) -> RuntimeResult:
            return RuntimeResult(
                termination_reason=reason,
                state=copy.deepcopy(state),
                snapshots=snapshots,
                audit_log=list(self.audit_log),
                steps_used=budget.steps_used,
                tokens_used=budget.tokens_used,
                usd_spent=budget.usd_spent,
                retries_used=retries_used,
            )

        while True:
            if current_node == "PLAN":
                state = copy.deepcopy(plan_fn(copy.deepcopy(state)))
                next_node = "ACT"
            elif current_node == "ACT":
                try:
                    state = copy.deepcopy(act_fn(copy.deepcopy(state), tool_executor))
                except _LoopStop as stop:
                    state["last_error"] = stop.detail or stop.reason.value
                    snapshots.append(
                        GraphSnapshot(
                            step_index=step_index,
                            node="ACT",
                            state=copy.deepcopy(state),
                            next_node=stop.reason.value,
                        )
                    )
                    return make_result(stop.reason)
                next_node = "VERIFY"
            elif current_node == "VERIFY":
                verdict = verify_fn(copy.deepcopy(state))
                state["verification"] = {
                    "passed": verdict.passed,
                    "reason": verdict.reason,
                    "retryable": verdict.retryable,
                }
                if verdict.passed:
                    next_node = "DONE"
                elif verdict.retryable and retries_used < max_retries:
                    next_node = "RETRY"
                else:
                    next_node = "FAILED"
            elif current_node == "RETRY":
                retries_used += 1
                next_node = "ACT"
            else:
                return make_result(RuntimeTerminationReason.VERIFICATION_FAILED)

            guard = guards.get((current_node, next_node))
            if guard is not None and not guard(copy.deepcopy(state)):
                state["last_error"] = f"edge_guard_blocked:{current_node}->{next_node}"
                snapshots.append(
                    GraphSnapshot(
                        step_index=step_index,
                        node=current_node,
                        state=copy.deepcopy(state),
                        next_node="FAILED",
                    )
                )
                return make_result(RuntimeTerminationReason.EDGE_GUARD_BLOCKED)

            snapshots.append(
                GraphSnapshot(
                    step_index=step_index,
                    node=current_node,
                    state=copy.deepcopy(state),
                    next_node=next_node,
                )
            )
            step_index += 1

            if next_node == "DONE":
                return make_result(RuntimeTerminationReason.DONE)
            if next_node == "FAILED":
                return make_result(RuntimeTerminationReason.VERIFICATION_FAILED)

            current_node = next_node
