from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
POLICY_DENIED = -32001
PROTOCOL_VERSION = "2024-11-05"


class MCPRPCError(Exception):
    """Raised by HardenedMCPClient when the server returns an error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data


class ToolExecutionError(Exception):
    """Raised for recoverable application-level tool failures returned as isError=True."""


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    actor_id: str
    allow_side_effects: bool = False
    approved_tools: frozenset[str] = frozenset()


@dataclass(frozen=True)
class AuditEvent:
    timestamp: str
    tenant_id: str
    actor_id: str
    method: str
    target: str
    decision: Literal["ALLOW", "DENY"]
    reason: str


def _default_clock() -> str:
    return datetime.now(UTC).isoformat()


class HardenedMCPServer:
    """Multi-tenant offline MCP server enforcing JSON-RPC 2.0, strict schemas, AppSec guards, and audit logs."""

    def __init__(
        self,
        *,
        base_dir: Path,
        resolver: Callable[[str], list[str]],
        fetcher: Callable[[str], tuple[int, str | None, str]],
        cmd_runner: Callable[[list[str]], str] | None = None,
        clock: Callable[[], str] | None = None,
        max_bytes: int = 16_384,
        max_redirects: int = 3,
    ) -> None:
        self._base_dir = base_dir
        self._resolver = resolver
        self._fetcher = fetcher
        self._cmd_runner = cmd_runner or (lambda argv: " ".join(argv))
        self._clock = clock or _default_clock
        self._max_bytes = max_bytes
        self._max_redirects = max_redirects
        self._initialized = False
        self._audit_log: list[AuditEvent] = []

    @property
    def audit_log(self) -> tuple[AuditEvent, ...]:
        return tuple(self._audit_log)

    def handle_raw(self, raw_payload: str, ctx: CallerContext) -> str | None:
        raise NotImplementedError("Implement HardenedMCPServer.handle_raw")


class HardenedMCPClient:
    """Offline MCP client bound to a CallerContext and injectable transport."""

    def __init__(
        self,
        transport: Callable[[str, CallerContext], str | None],
        ctx: CallerContext,
    ) -> None:
        self._transport = transport
        self._ctx = ctx
        self._next_id = 0

    def initialize(
        self,
        client_name: str = "pyquest-boss-client",
        client_version: str = "1.0.0",
    ) -> dict[str, Any]:
        raise NotImplementedError("Implement HardenedMCPClient.initialize")

    def list_tools(self) -> list[dict[str, Any]]:
        raise NotImplementedError("Implement HardenedMCPClient.list_tools")

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        raise NotImplementedError("Implement HardenedMCPClient.call_tool")

    def read_resource(self, uri: str) -> dict[str, Any]:
        raise NotImplementedError("Implement HardenedMCPClient.read_resource")
