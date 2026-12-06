from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

Fetcher = Callable[[str], tuple[int, dict[str, str], str]]
Resolver = Callable[[str], list[str]]


class GatewayPolicyError(ValueError):
    """Raised when a tool invocation violates schema, approval, SSRF, or path policy."""


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    user_id: str
    approved_side_effects: bool = False


@dataclass(frozen=True)
class AuditEntry:
    tenant_id: str
    user_id: str
    tool: str
    status: str
    detail: str


class FetchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1)


class ReadFileArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rel_path: str = Field(min_length=1)


class DeleteArtifactArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rel_path: str = Field(min_length=1)


class PromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str


class ToolCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1)
    arguments: dict[str, object]


class ApiKeyStore:
    """Timing-safe scrypt API-key store."""

    def __init__(self) -> None:
        raise NotImplementedError("Implement ApiKeyStore.__init__")

    def register_key(
        self,
        key_id: str,
        raw_secret: str,
        tenant_id: str,
        user_id: str,
        *,
        approved_side_effects: bool = False,
    ) -> None:
        """Hash raw_secret with scrypt (n=16384, r=8, p=1, dklen=32) and store caller metadata."""
        raise NotImplementedError("Implement ApiKeyStore.register_key")

    def authenticate(self, key_id: str, raw_secret: str) -> CallerContext | None:
        """Authenticate key_id/raw_secret with scrypt timing parity on missing keys."""
        raise NotImplementedError("Implement ApiKeyStore.authenticate")


def check_input_guardrail(prompt: str, max_tokens: int = 200) -> tuple[bool, str, str | None]:
    """Normalize prompt, reject EMPTY_INPUT / TOKEN_BUDGET_EXCEEDED / PROMPT_INJECTION, and redact PII.

    Returns (allowed, sanitized_prompt, reason).
    """
    raise NotImplementedError("Implement check_input_guardrail")


def sanitize_tool_output(raw_text: str, *, source: str) -> tuple[str, tuple[str, ...]]:
    """Normalize, escape breakout tags, redact indirect injections & PII, and wrap in <untrusted_data>."""
    raise NotImplementedError("Implement sanitize_tool_output")


class EnterpriseTrustGateway:
    """Hardened AI Trust & Tool Security Gateway."""

    def __init__(
        self,
        *,
        base_dir: Path,
        fetcher: Fetcher,
        resolver: Resolver,
        key_store: ApiKeyStore,
    ) -> None:
        raise NotImplementedError("Implement EnterpriseTrustGateway.__init__")

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        raise NotImplementedError("Implement EnterpriseTrustGateway.audit_log")

    def execute_prompt(self, caller: CallerContext, prompt: str) -> dict[str, object]:
        """Run input guardrail, append AuditEntry, and return {'allowed', 'reason', 'sanitized_prompt'}."""
        raise NotImplementedError("Implement EnterpriseTrustGateway.execute_prompt")

    def call_tool(
        self,
        caller: CallerContext,
        tool_name: str,
        arguments: dict[str, object],
    ) -> dict[str, object]:
        """Validate schema, enforce approval/SSRF/path gates, sanitize output, and audit."""
        raise NotImplementedError("Implement EnterpriseTrustGateway.call_tool")


def create_gateway_app(gateway: EnterpriseTrustGateway) -> FastAPI:
    """Create FastAPI app with X-Key-ID / X-Key-Secret auth, /prompt, /tools/call, and /audit."""
    raise NotImplementedError("Implement create_gateway_app")
