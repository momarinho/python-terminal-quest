from __future__ import annotations

import fnmatch
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal


class HarnessPolicyError(Exception):
    """Raised when a harness permission, alias, or hook policy blocks execution."""


@dataclass(frozen=True)
class HookDecision:
    """Decision returned by a PreToolUse hook."""

    action: Literal["allow", "deny", "rewrite"]
    reason: str = ""
    rewritten_args: dict[str, Any] | None = None


PreToolHook = Callable[[str, dict[str, Any]], HookDecision]
PostToolHook = Callable[[str, dict[str, Any], Any], Any]


@dataclass(frozen=True)
class PathPolicy:
    """Deterministic filesystem boundary policy."""

    allowed_roots: tuple[Path, ...]
    denied_patterns: tuple[str, ...] = (".env", ".git", "id_rsa")

    def validate(self, raw_path: str) -> Path:
        """Resolve raw_path and enforce allowed_roots and denied_patterns."""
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
    """Deterministic shell command allowlist and metacharacter policy."""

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
        """Validate command against denied_tokens and allowed_commands, returning argv."""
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
    """Definition of a progressive-disclosure Agent Skill."""

    name: str
    description: str
    triggers: tuple[str, ...]
    instructions: str
    scripts: dict[str, str] = field(default_factory=dict)


class SkillRegistry:
    """3-level progressive disclosure registry for Agent Skills."""

    def __init__(self) -> None:
        self._skills: dict[str, SkillSpec] = {}

    def register(self, skill: SkillSpec) -> None:
        self._skills[skill.name] = skill

    def list_catalog(self) -> list[dict[str, Any]]:
        """Level 1: return only name, description, and triggers."""
        return [
            {
                "name": skill.name,
                "description": skill.description,
                "triggers": list(skill.triggers),
            }
            for skill in self._skills.values()
        ]

    def match_skills(self, query: str) -> list[str]:
        """Return registered skill names matching query (case-insensitive)."""
        lowered = query.lower()
        matched: list[str] = []
        for skill in self._skills.values():
            if skill.name.lower() in lowered or any(
                trig.lower() in lowered for trig in skill.triggers
            ):
                matched.append(skill.name)
        return matched

    def load_skill(self, name: str) -> dict[str, Any]:
        """Level 2: return name, description, instructions, and sorted available_scripts."""
        skill = self._skills[name]
        return {
            "name": skill.name,
            "description": skill.description,
            "instructions": skill.instructions,
            "available_scripts": sorted(skill.scripts.keys()),
        }

    def load_script(self, skill_name: str, script_name: str) -> str:
        """Level 3: return a specific script body for a skill."""
        skill = self._skills[skill_name]
        return skill.scripts[script_name]


@dataclass
class _RegisteredTool:
    name: str
    handler: Callable[[dict[str, Any]], Any]
    path_arg: str | None = None
    command_arg: str | None = None


class HarnessEngine:
    """Deterministic tool execution harness with aliases, policies, and hooks."""

    def __init__(
        self,
        *,
        aliases: dict[str, str] | None = None,
        path_policy: PathPolicy | None = None,
        command_policy: CommandPolicy | None = None,
    ) -> None:
        self._aliases: dict[str, str] = dict(aliases or {})
        self._path_policy = path_policy
        self._command_policy = command_policy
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
        """Resolve aliases to a registered canonical tool name."""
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

    def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Canonicalize, run PreToolUse hooks, enforce policies, execute, and run PostToolUse hooks."""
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
                raw_path = str(current_args.get(tool.path_arg, ""))
                self._path_policy.validate(raw_path)
            if tool.command_arg is not None and self._command_policy is not None:
                raw_cmd = str(current_args.get(tool.command_arg, ""))
                self._command_policy.validate(raw_cmd)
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
