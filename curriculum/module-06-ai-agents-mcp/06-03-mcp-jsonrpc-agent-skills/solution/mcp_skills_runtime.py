from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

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


def _error_response(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _success_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


_SIMPLE_JSON_TYPES: dict[str, type[Any]] = {
    "string": str,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}


def _matches_schema_type(value: Any, schema_type: str) -> bool:
    if schema_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if schema_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    expected = _SIMPLE_JSON_TYPES.get(schema_type)
    if expected is not None:
        return isinstance(value, expected)
    return True


def _validate_tool_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> str | None:
    if not isinstance(schema, dict):
        return None
    schema_type = schema.get("type")
    if schema_type is not None and schema_type != "object":
        return f"Unsupported tool schema type: {schema_type}"

    required = schema.get("required", [])
    if isinstance(required, list):
        for field in required:
            if isinstance(field, str) and field not in arguments:
                return f"Missing required argument: {field}"

    properties = schema.get("properties", {})
    if isinstance(properties, dict):
        for key, value in arguments.items():
            prop_schema = properties.get(key)
            if not isinstance(prop_schema, dict):
                continue
            expected_type = prop_schema.get("type")
            if isinstance(expected_type, str):
                if not _matches_schema_type(value, expected_type):
                    return f"Invalid type for argument '{key}': expected {expected_type}"
            elif isinstance(expected_type, list):
                valid_types = [t for t in expected_type if isinstance(t, str)]
                if valid_types and not any(_matches_schema_type(value, t) for t in valid_types):
                    return f"Invalid type for argument '{key}': expected one of {valid_types}"
    return None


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
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            return json.dumps(_error_response(None, PARSE_ERROR, "Parse error"))

        response = self.handle_request(payload)
        if response is None:
            return None
        return json.dumps(response)

    def handle_request(self, request: Any) -> dict[str, Any] | None:
        if not isinstance(request, dict):
            return _error_response(None, INVALID_REQUEST, "Request must be a JSON object")

        has_id = "id" in request
        req_id = request.get("id")
        method = request.get("method")
        if request.get("jsonrpc") != "2.0" or not isinstance(method, str) or not method.strip():
            return _error_response(req_id if has_id else None, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")

        raw_params = request.get("params")
        if raw_params is None:
            params: dict[str, Any] = {}
        elif isinstance(raw_params, dict):
            params = raw_params
        else:
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "params must be an object")

        if method == "notifications/initialized":
            return None if not has_id else _success_response(req_id, {})

        if method == "initialize":
            self._initialized = True
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": self.name, "version": self.version},
            }
            return None if not has_id else _success_response(req_id, result)

        if method in {"tools/list", "tools/call", "resources/read"} and not self._initialized:
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, "Server not initialized")

        if method == "tools/list":
            tools = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "inputSchema": tool.input_schema,
                }
                for tool in self._tools.values()
            ]
            return None if not has_id else _success_response(req_id, {"tools": tools})

        if method == "tools/call":
            return self._handle_tool_call(req_id, has_id, params)

        if method == "resources/read":
            return self._handle_resource_read(req_id, has_id, params)

        return None if not has_id else _error_response(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")

    def _handle_tool_call(self, req_id: Any, has_id: bool, params: dict[str, Any]) -> dict[str, Any] | None:
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(tool_name, str) or not tool_name.strip() or not isinstance(arguments, dict):
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "Invalid tools/call parameters")

        tool = self._tools.get(tool_name)
        if tool is None:
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, f"Unknown tool: {tool_name}")

        validation_error = _validate_tool_arguments(tool.input_schema, arguments)
        if validation_error is not None:
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, validation_error)

        try:
            output = tool.handler(arguments)
        except ToolExecutionError as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            return None if not has_id else _success_response(req_id, result)
        except (ValueError, TypeError, KeyError) as exc:
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, str(exc))
        except Exception:
            return None if not has_id else _error_response(req_id, INTERNAL_ERROR, "Internal tool execution error")

        text = output if isinstance(output, str) else json.dumps(output)
        result = {"content": [{"type": "text", "text": text}], "isError": False}
        return None if not has_id else _success_response(req_id, result)

    def _handle_resource_read(self, req_id: Any, has_id: bool, params: dict[str, Any]) -> dict[str, Any] | None:
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "Invalid resources/read uri")

        resource = self._resources.get(uri)
        if resource is None:
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, f"Unknown resource: {uri}")

        try:
            text = resource.reader()
        except Exception:
            return None if not has_id else _error_response(req_id, INTERNAL_ERROR, "Failed to read resource")

        result = {"contents": [{"uri": uri, "mimeType": resource.mime_type, "text": text}]}
        return None if not has_id else _success_response(req_id, result)


class MCPClient:
    """Offline JSON-RPC 2.0 MCP client bound to an injectable transport."""

    def __init__(self, transport: Callable[[str], str | None]) -> None:
        self._transport = transport
        self._next_id = 0

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        raw_reply = self._transport(json.dumps(payload))
        if raw_reply is None:
            raise MCPRPCError(INTERNAL_ERROR, f"Empty response for method {method}")
        data = json.loads(raw_reply)
        if "error" in data:
            err = data["error"]
            raise MCPRPCError(err["code"], err["message"], err.get("data"))
        return dict(data["result"])

    def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._transport(json.dumps(payload))

    def initialize(
        self,
        client_name: str = "pyquest-client",
        client_version: str = "1.0.0",
    ) -> dict[str, Any]:
        result = self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "clientInfo": {"name": client_name, "version": client_version},
                "capabilities": {},
            },
        )
        self._notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        result = self._request("tools/list")
        return list(result["tools"])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})

    def read_resource(self, uri: str) -> dict[str, Any]:
        return self._request("resources/read", {"uri": uri})


def _parse_skill_file(skill_md: Path) -> tuple[dict[str, Any], str]:
    raw = skill_md.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"Skill file missing YAML frontmatter: {skill_md}")
    closing_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            closing_idx = idx
            break
    if closing_idx is None:
        raise ValueError(f"Skill file missing closing frontmatter delimiter: {skill_md}")
    frontmatter_raw = "\n".join(lines[1:closing_idx])
    metadata = yaml.safe_load(frontmatter_raw) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"Skill frontmatter must be a mapping: {skill_md}")
    body = "\n".join(lines[closing_idx + 1 :]).strip()
    return metadata, body


class SkillLoader:
    """3-level progressive disclosure loader for Agent Skills (SKILL.md)."""

    def __init__(self, skills_root: Path) -> None:
        self.skills_root = Path(skills_root)

    def _find_skill_dirs(self) -> dict[str, tuple[Path, dict[str, Any], str]]:
        found: dict[str, tuple[Path, dict[str, Any], str]] = {}
        if not self.skills_root.exists():
            return found
        for entry in self.skills_root.iterdir():
            if not entry.is_dir():
                continue
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file():
                continue
            meta, body = _parse_skill_file(skill_md)
            name = str(meta.get("name", "")).strip()
            description = str(meta.get("description", "")).strip()
            if name and description:
                found[name] = (entry, meta, body)
        return found

    def discover_skills(self) -> list[SkillMetadata]:
        found = self._find_skill_dirs()
        return [
            SkillMetadata(name=name, description=str(meta["description"]).strip())
            for name, (_, meta, _) in sorted(found.items(), key=lambda item: item[0])
        ]

    def load_skill_body(self, name: str) -> str:
        found = self._find_skill_dirs()
        if name not in found:
            raise SkillNotFoundError(f"Unknown skill: {name}")
        return found[name][2]

    def load_reference(self, name: str, relative_path: str) -> str:
        found = self._find_skill_dirs()
        if name not in found:
            raise SkillNotFoundError(f"Unknown skill: {name}")
        skill_dir = found[name][0].resolve()
        target = (skill_dir / relative_path).resolve()
        if not target.is_relative_to(skill_dir) or not target.is_file():
            raise SkillPathError(f"Blocked reference path outside skill directory: {relative_path}")
        return target.read_text(encoding="utf-8")
