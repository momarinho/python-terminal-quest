from __future__ import annotations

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
        raise NotImplementedError("Implement PathPolicy.validate")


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
        raise NotImplementedError("Implement CommandPolicy.validate")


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
        raise NotImplementedError("Implement SkillRegistry.list_catalog")

    def match_skills(self, query: str) -> list[str]:
        """Return registered skill names matching query (case-insensitive)."""
        raise NotImplementedError("Implement SkillRegistry.match_skills")

    def load_skill(self, name: str) -> dict[str, Any]:
        """Level 2: return name, description, instructions, and sorted available_scripts."""
        raise NotImplementedError("Implement SkillRegistry.load_skill")

    def load_script(self, skill_name: str, script_name: str) -> str:
        """Level 3: return a specific script body for a skill."""
        raise NotImplementedError("Implement SkillRegistry.load_script")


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
        raise NotImplementedError("Implement HarnessEngine.resolve_tool_name")

    def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Canonicalize, run PreToolUse hooks, enforce policies, execute, and run PostToolUse hooks."""
        raise NotImplementedError("Implement HarnessEngine.execute")
