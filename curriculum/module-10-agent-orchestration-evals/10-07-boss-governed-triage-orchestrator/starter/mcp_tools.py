from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class McpToolError(RuntimeError):
    """Base error for hardened MCP tool execution."""


class TenantIsolationError(McpToolError):
    """Raised when a tool argument targets another tenant."""


class PromptInjectionError(McpToolError):
    """Raised when direct or indirect prompt injection is detected."""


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

    tenant_id: str = Field(min_length=2)
    ticket_id: str = Field(min_length=2)


class EscalateIncidentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=2)
    ticket_id: str = Field(min_length=2)
    severity: str = Field(pattern=r"^(sev1|sev2|sev3)$")


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    arg_model: type[BaseModel]
    handler: Callable[[BaseModel], str]
    high_impact: bool = False


class HardenedMcpRegistry:
    """Allowlisted MCP tool registry enforcing Pydantic schemas, tenant scope, and injection checks."""

    def __init__(self) -> None:
        self._tools: dict[str, McpToolSpec] = {}

    def register(
        self,
        name: str,
        arg_model: type[BaseModel],
        handler: Callable[[BaseModel], str],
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
        *,
        caller_tenant_id: str,
    ) -> str:
        # TODO: Validate tool allowlist, Pydantic args, tenant isolation, and injection scans.
        raise NotImplementedError("TODO: HardenedMcpRegistry.call")
