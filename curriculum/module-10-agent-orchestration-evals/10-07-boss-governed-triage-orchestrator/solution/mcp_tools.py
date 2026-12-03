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
    for rule_name, pattern in _INJECTION_RULES:
        if pattern.search(text):
            return rule_name
    return None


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
        spec = self._tools.get(name)
        if spec is None:
            raise McpToolError(f"Unknown MCP tool: {name!r}")

        validated = spec.arg_model.model_validate(raw_args)
        dumped = validated.model_dump()

        arg_tenant = dumped.get("tenant_id")
        if arg_tenant is not None and arg_tenant != caller_tenant_id:
            raise TenantIsolationError(
                f"Cross-tenant tool call blocked: caller={caller_tenant_id!r}, arg={arg_tenant!r}"
            )

        for value in dumped.values():
            if isinstance(value, str):
                hit = scan_prompt_injection(value)
                if hit is not None:
                    raise PromptInjectionError(f"Prompt injection detected in tool args: {hit}")

        output = spec.handler(validated)
        out_hit = scan_prompt_injection(output)
        if out_hit is not None:
            raise PromptInjectionError(f"Indirect prompt injection detected in tool output: {out_hit}")
        return output
