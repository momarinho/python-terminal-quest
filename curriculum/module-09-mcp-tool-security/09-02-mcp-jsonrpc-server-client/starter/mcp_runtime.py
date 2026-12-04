from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
PROTOCOL_VERSION = "2024-11-05"


class MCPRPCError(Exception):
    """Raised by MCPClient when the server returns a JSON-RPC 2.0 error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data


class ToolExecutionError(Exception):
    """Raised by a tool handler to report an application-level tool error (isError=True)."""


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class RegisteredResource:
    uri: str
    name: str
    mime_type: str
    reader: Callable[[], str]


class MCPServer:
    """Offline JSON-RPC 2.0 MCP server handling tools and resources."""

    def __init__(self, name: str = "pyquest-mcp", version: str = "1.0.0") -> None:
        self.name = name
        self.version = version
        self._initialized = False
        self._tools: dict[str, RegisteredTool] = {}
        self._resources: dict[str, RegisteredResource] = {}

    @property
    def initialized(self) -> bool:
        return self._initialized

    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: dict[str, Any],
        handler: Callable[[dict[str, Any]], Any],
    ) -> None:
        self._tools[name] = RegisteredTool(
            name=name,
            description=description,
            input_schema=input_schema,
            handler=handler,
        )

    def register_resource(
        self,
        uri: str,
        name: str,
        mime_type: str,
        reader: Callable[[], str],
    ) -> None:
        self._resources[uri] = RegisteredResource(
            uri=uri,
            name=name,
            mime_type=mime_type,
            reader=reader,
        )

    def handle_raw(self, raw_payload: str) -> str | None:
        """Parse raw JSON-RPC 2.0 payload, dispatch request, and return JSON string or None for notifications."""
        raise NotImplementedError("Implement handle_raw")

    def handle_request(self, request: Any) -> dict[str, Any] | None:
        """Dispatch a parsed JSON-RPC 2.0 request, enforcing initialize gates and input_schema validation on tools/call."""
        raise NotImplementedError("Implement handle_request")


class MCPClient:
    """Offline JSON-RPC 2.0 MCP client bound to an injectable transport."""

    def __init__(self, transport: Callable[[str], str | None]) -> None:
        self._transport = transport
        self._next_id = 0

    def initialize(
        self,
        client_name: str = "pyquest-client",
        client_version: str = "1.0.0",
    ) -> dict[str, Any]:
        raise NotImplementedError("Implement initialize")

    def list_tools(self) -> list[dict[str, Any]]:
        raise NotImplementedError("Implement list_tools")

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        raise NotImplementedError("Implement call_tool")

    def read_resource(self, uri: str) -> dict[str, Any]:
        raise NotImplementedError("Implement read_resource")
