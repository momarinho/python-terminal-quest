from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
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


class SkillNotFoundError(LookupError):
    """Raised when a requested Agent Skill does not exist."""


class SkillPathError(PermissionError):
    """Raised when a skill reference path escapes the skill directory."""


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


@dataclass(frozen=True)
class SkillMetadata:
    """Level 1 progressive-disclosure metadata from SKILL.md frontmatter."""

    name: str
    description: str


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
        """Parse JSON-RPC 2.0 string payload and return serialized response or None for notifications."""
        raise NotImplementedError("Implement MCPServer.handle_raw")

    def handle_request(self, request: Any) -> dict[str, Any] | None:
        """Dispatch initialize, notifications/initialized, tools/list, tools/call, and resources/read."""
        raise NotImplementedError("Implement MCPServer.handle_request")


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
        """Send initialize request followed by notifications/initialized."""
        raise NotImplementedError("Implement MCPClient.initialize")

    def list_tools(self) -> list[dict[str, Any]]:
        """Call tools/list and return the list of tool descriptors."""
        raise NotImplementedError("Implement MCPClient.list_tools")

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call tools/call and return the tool result dict."""
        raise NotImplementedError("Implement MCPClient.call_tool")

    def read_resource(self, uri: str) -> dict[str, Any]:
        """Call resources/read and return the resource contents dict."""
        raise NotImplementedError("Implement MCPClient.read_resource")


class SkillLoader:
    """3-level progressive disclosure loader for Agent Skills (SKILL.md)."""

    def __init__(self, skills_root: Path) -> None:
        self.skills_root = Path(skills_root)

    def discover_skills(self) -> list[SkillMetadata]:
        """Level 1: Return SkillMetadata (name, description) sorted by name without loading bodies."""
        raise NotImplementedError("Implement SkillLoader.discover_skills")

    def load_skill_body(self, name: str) -> str:
        """Level 2: Return the markdown body of SKILL.md for the named skill; raise SkillNotFoundError."""
        raise NotImplementedError("Implement SkillLoader.load_skill_body")

    def load_reference(self, name: str, relative_path: str) -> str:
        """Level 3: Load auxiliary file inside the skill dir; raise SkillPathError on traversal."""
        raise NotImplementedError("Implement SkillLoader.load_reference")
