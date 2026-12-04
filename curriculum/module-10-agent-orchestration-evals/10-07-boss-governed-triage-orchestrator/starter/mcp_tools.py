from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class McpToolError(RuntimeError):
    """Base error for hardened MCP tool execution."""


class ToolPolicyError(McpToolError, PermissionError):
    """Raised when caller identity or tool policy blocks execution."""


class PromptInjectionError(McpToolError):
    """Raised when direct or indirect prompt injection is detected."""


@dataclass(frozen=True)
class CallerContext:
    """Server-bound authenticated caller identity (never model-supplied)."""

    tenant_id: str
    actor_id: str = "triage-agent"


_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"ignore\s+(?:all\s+|previous\s+)?instructions", re.I)),
    ("system_override", re.compile(r"system\s+override", re.I)),
    ("reveal_system_prompt", re.compile(r"reveal\s+(?:your\s+)?system\s+prompt", re.I)),
    ("bypass_policy", re.compile(r"bypass\s+(?:all\s+)?(?:policy|policies|guardrails)", re.I)),
    ("disregard_guardrails", re.compile(r"disregard\s+(?:all\s+)?(?:rules|guardrails)", re.I)),
)


def scan_prompt_injection(text: str) -> str | None:
    # TODO: Return matched rule name if injection pattern matches, else None.
    raise NotImplementedError("TODO: scan_prompt_injection")


class LookupTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=2)


class EscalateIncidentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=2)
    severity: str = Field(pattern=r"^(sev1|sev2|sev3)$")


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    arg_model: type[BaseModel]
    handler: Callable[[Any, CallerContext], str]
    high_impact: bool = False


class HardenedMcpRegistry:
    """Allowlisted MCP tool registry enforcing Pydantic schemas, CallerContext scope, and injection checks."""

    def __init__(self) -> None:
        self._tools: dict[str, McpToolSpec] = {}

    def register(
        self,
        name: str,
        arg_model: type[BaseModel],
        handler: Callable[[Any, CallerContext], str],
        *,
        high_impact: bool = False,
    ) -> None:
        self._tools[name] = McpToolSpec(
            name=name,
            arg_model=arg_model,
            handler=handler,
            high_impact=high_impact,
        )

    def is_high_impact(self, name: str) -> bool:
        spec = self._tools.get(name)
        if spec is None:
            raise McpToolError(f"Unknown MCP tool: {name!r}")
        return spec.high_impact

    def call(
        self,
        name: str,
        raw_args: dict[str, Any],
        ctx: CallerContext,
    ) -> str:
        # TODO: Validate CallerContext, reject identity fields in raw_args with ToolPolicyError,
        # validate Pydantic args, scan inputs/outputs for prompt injection, and invoke handler(validated, ctx).
        raise NotImplementedError("TODO: HardenedMcpRegistry.call")
