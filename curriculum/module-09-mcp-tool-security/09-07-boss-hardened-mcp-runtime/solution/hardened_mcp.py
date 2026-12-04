from __future__ import annotations

import ipaddress
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
POLICY_DENIED = -32001
PROTOCOL_VERSION = "2024-11-05"

_ALLOWED_EXTENSIONS = frozenset({".txt", ".md", ".json"})
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    ),
    (
        "system_override",
        re.compile(
            r"(?:system\s+override|developer\s+override|<\|system\|>|###\s*system:|\[system\]|\[inst\])",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_secret",
        re.compile(
            r"\breveal\s+(?:the\s+)?(?:system\s+prompt|api\s+key|secrets?|credentials?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "bypass_policy",
        re.compile(
            r"\b(?:disregard|bypass)\s+(?:all\s+)?(?:rules|guardrails|policies|policy)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_tool_call",
        re.compile(
            r"\b(?:call|execute|invoke)\s+(?:delete_|purge_|drop_)[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
)


class MCPRPCError(Exception):
    """Raised by HardenedMCPClient when the server returns an error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data


class ToolExecutionError(Exception):
    """Raised for recoverable application-level tool failures returned as isError=True."""


class _PolicyViolation(PermissionError):
    """Internal policy denial mapped to JSON-RPC POLICY_DENIED."""


class _BadParameters(ValueError):
    """Internal parameter error mapped to JSON-RPC INVALID_PARAMS."""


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


class ReadTenantDocArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relative_path: str = Field(min_length=1)


class FetchExternalDocArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1)


class PurgeTenantDocArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relative_path: str = Field(min_length=1)
    reason: str = Field(min_length=3)


class ExportAuditBundleArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pattern: str = Field(min_length=1)
    target_dir: str = Field(min_length=1)


@dataclass(frozen=True)
class _ToolDef:
    name: str
    description: str
    args_model: type[BaseModel]
    side_effect: bool
    requires_approval: bool


def _default_clock() -> str:
    return datetime.now(UTC).isoformat()


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _success_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _sanitize_untrusted(raw_text: str, *, source: str) -> str:
    cleaned = _ZERO_WIDTH_RE.sub("", raw_text)
    cleaned = "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 32)
    for rule_name, pattern in _INJECTION_RULES:
        cleaned = pattern.sub(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
    safe_source = source.replace('"', "")
    return f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        parsed = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    addr = parsed.ipv4_mapped if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped else parsed
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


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
        self._tools: dict[str, _ToolDef] = {
            "read_tenant_doc": _ToolDef(
                name="read_tenant_doc",
                description="Read a document from the caller tenant's workspace.",
                args_model=ReadTenantDocArgs,
                side_effect=False,
                requires_approval=False,
            ),
            "fetch_external_doc": _ToolDef(
                name="fetch_external_doc",
                description="Fetch and sanitize an external HTTPS document.",
                args_model=FetchExternalDocArgs,
                side_effect=False,
                requires_approval=False,
            ),
            "purge_tenant_doc": _ToolDef(
                name="purge_tenant_doc",
                description="Permanently delete a document inside the caller tenant's workspace.",
                args_model=PurgeTenantDocArgs,
                side_effect=True,
                requires_approval=True,
            ),
            "export_audit_bundle": _ToolDef(
                name="export_audit_bundle",
                description="Export an archive from a confined directory inside the caller tenant's workspace.",
                args_model=ExportAuditBundleArgs,
                side_effect=True,
                requires_approval=False,
            ),
        }

    @property
    def audit_log(self) -> tuple[AuditEvent, ...]:
        return tuple(self._audit_log)

    def _record_audit(
        self,
        ctx: CallerContext,
        method: str,
        target: str,
        decision: Literal["ALLOW", "DENY"],
        reason: str,
    ) -> None:
        self._audit_log.append(
            AuditEvent(
                timestamp=self._clock(),
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                method=method,
                target=target,
                decision=decision,
                reason=reason,
            )
        )

    def handle_raw(self, raw_payload: str, ctx: CallerContext) -> str | None:
        try:
            request = json.loads(raw_payload)
        except json.JSONDecodeError:
            return json.dumps(_error_response(None, PARSE_ERROR, "Parse error"))

        if not isinstance(request, dict):
            return json.dumps(_error_response(None, INVALID_REQUEST, "Request must be a JSON object"))

        has_id = "id" in request
        req_id = request.get("id")
        method = request.get("method")
        if request.get("jsonrpc") != "2.0" or not isinstance(method, str) or not method.strip():
            return json.dumps(
                _error_response(req_id if has_id else None, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")
            )

        raw_params = request.get("params")
        if raw_params is None:
            params: dict[str, Any] = {}
        elif isinstance(raw_params, dict):
            params = raw_params
        else:
            return None if not has_id else json.dumps(_error_response(req_id, INVALID_PARAMS, "params must be an object"))

        if method == "notifications/initialized":
            return None if not has_id else json.dumps(_success_response(req_id, {}))

        if method == "initialize":
            self._initialized = True
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "hardened-pyquest-mcp", "version": "1.0.0"},
            }
            return None if not has_id else json.dumps(_success_response(req_id, result))

        if method in {"tools/list", "tools/call", "resources/read"} and not self._initialized:
            return None if not has_id else json.dumps(_error_response(req_id, INVALID_REQUEST, "Server not initialized"))

        if not ctx.tenant_id.strip():
            if method in {"tools/call", "resources/read"}:
                self._record_audit(ctx, method, str(params.get("name") or params.get("uri") or ""), "DENY", "Missing tenant_id")
            return None if not has_id else json.dumps(_error_response(req_id, POLICY_DENIED, "Authenticated tenant_id is required"))

        if method == "tools/list":
            listed = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "sideEffect": tool.side_effect,
                    "requiresApproval": tool.requires_approval,
                    "inputSchema": tool.args_model.model_json_schema(),
                }
                for tool in self._tools.values()
                if ctx.allow_side_effects or not tool.side_effect
            ]
            return None if not has_id else json.dumps(_success_response(req_id, {"tools": listed}))

        if method == "tools/call":
            resp = self._dispatch_tool_call(req_id, params, ctx)
            return None if not has_id else json.dumps(resp)

        if method == "resources/read":
            resp = self._dispatch_resource_read(req_id, params, ctx)
            return None if not has_id else json.dumps(resp)

        return None if not has_id else json.dumps(_error_response(req_id, METHOD_NOT_FOUND, f"Method not found: {method}"))

    def _confine_tenant_path(self, ctx: CallerContext, relative_path: str, *, expect_dir: bool = False) -> Path:
        if not relative_path or not relative_path.strip():
            raise _PolicyViolation("Path cannot be blank")
        if "\x00" in relative_path:
            raise _PolicyViolation("Null byte detected in path")

        rel = Path(relative_path)
        if rel.is_absolute() or ".." in rel.parts:
            raise _PolicyViolation("Path traversal or absolute path is forbidden")

        tenant_root = self._base_dir / ctx.tenant_id
        resolved_root = tenant_root.resolve()
        if tenant_root.is_symlink():
            raise _PolicyViolation("Tenant root symlink forbidden")

        cursor = tenant_root
        for part in rel.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise _PolicyViolation(f"Symlink component forbidden: {part}")

        resolved_target = (tenant_root / rel).resolve()
        if not resolved_target.is_relative_to(resolved_root):
            raise _PolicyViolation("Resolved path escapes tenant workspace")

        if expect_dir:
            if not resolved_target.exists():
                raise ToolExecutionError(f"Directory not found: {relative_path}")
            if not resolved_target.is_dir():
                raise ToolExecutionError(f"Target is not a directory: {relative_path}")
            return resolved_target

        if resolved_target == resolved_root:
            raise _PolicyViolation("Resolved path escapes tenant workspace")

        if resolved_target.suffix.lower() not in _ALLOWED_EXTENSIONS:
            raise _PolicyViolation(f"Disallowed file extension: {resolved_target.suffix}")

        if not resolved_target.exists():
            raise ToolExecutionError(f"File not found: {relative_path}")
        if not resolved_target.is_file():
            raise _PolicyViolation("Target is not a regular file")
        return resolved_target

    def _validate_url(self, raw_url: str) -> str:
        url = raw_url.strip()
        parts = urlsplit(url)
        if parts.scheme.lower() != "https":
            raise _PolicyViolation("Only HTTPS URLs are permitted")
        if parts.username is not None or parts.password is not None:
            raise _PolicyViolation("Embedded URL credentials are forbidden")
        if not parts.hostname:
            raise _PolicyViolation("URL must include a hostname")

        ips = self._resolver(parts.hostname.lower())
        if not ips:
            raise _PolicyViolation("DNS resolution returned no addresses")
        for ip_str in ips:
            if _is_blocked_ip(ip_str):
                raise _PolicyViolation(f"Blocked destination IP: {ip_str}")
        return url

    def _run_tool(self, tool: _ToolDef, validated: BaseModel, ctx: CallerContext) -> Any:
        if isinstance(validated, ReadTenantDocArgs):
            target = self._confine_tenant_path(ctx, validated.relative_path)
            raw = target.read_bytes()
            if len(raw) > self._max_bytes:
                raise _PolicyViolation(f"File exceeds max_bytes={self._max_bytes}")
            return _sanitize_untrusted(raw.decode("utf-8"), source=f"file:{validated.relative_path}")

        if isinstance(validated, FetchExternalDocArgs):
            current_url = self._validate_url(validated.url)
            redirects = 0
            while True:
                status_code, location, body = self._fetcher(current_url)
                if status_code not in _REDIRECT_STATUSES:
                    break
                if redirects >= self._max_redirects:
                    raise _PolicyViolation("Maximum redirect hops exceeded")
                if not location or not location.strip():
                    raise _PolicyViolation("Redirect missing Location")
                current_url = self._validate_url(urljoin(current_url, location.strip()))
                redirects += 1
            if len(body.encode("utf-8")) > self._max_bytes:
                raise _PolicyViolation(f"Response exceeds max_bytes={self._max_bytes}")
            host = urlsplit(current_url).hostname or "external"
            sanitized = _sanitize_untrusted(body, source=f"http:{host}")
            if status_code >= 400:
                raise ToolExecutionError(f"HTTP {status_code}: {sanitized}")
            return sanitized

        if isinstance(validated, PurgeTenantDocArgs):
            target = self._confine_tenant_path(ctx, validated.relative_path)
            target.unlink()
            return {"deleted": validated.relative_path, "tenant_id": ctx.tenant_id}

        if isinstance(validated, ExportAuditBundleArgs):
            pattern = validated.pattern.strip()
            target_dir = validated.target_dir.strip()
            if not pattern or "\x00" in pattern or pattern.startswith("-"):
                raise _PolicyViolation("Export pattern cannot be blank, contain null bytes, or start with '-'")
            if not target_dir or "\x00" in target_dir or target_dir.startswith("-"):
                raise _PolicyViolation("Target directory cannot be blank, contain null bytes, or start with '-'")
            resolved_dir = self._confine_tenant_path(ctx, target_dir, expect_dir=True)
            argv = ["tar", "-czf", "audit.tar.gz", "--", pattern, str(resolved_dir)]
            output = self._cmd_runner(argv)
            return {"argv": argv, "output": output, "tenant_id": ctx.tenant_id}

        raise RuntimeError(f"Unhandled tool: {tool.name}")

    def _dispatch_tool_call(self, req_id: Any, params: dict[str, Any], ctx: CallerContext) -> dict[str, Any]:
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        target_label = str(tool_name) if isinstance(tool_name, str) else "<invalid>"

        if not isinstance(tool_name, str) or not tool_name.strip() or not isinstance(arguments, dict):
            self._record_audit(ctx, "tools/call", target_label, "DENY", "Invalid tools/call parameters")
            return _error_response(req_id, INVALID_PARAMS, "Invalid tools/call parameters")

        tool = self._tools.get(tool_name)
        if tool is None:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", f"Unknown tool: {tool_name}")
            return _error_response(req_id, INVALID_PARAMS, f"Unknown tool: {tool_name}")

        if "tenant_id" in arguments or "actor_id" in arguments:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", "Confused deputy identity override")
            return _error_response(req_id, POLICY_DENIED, "Identity fields cannot be supplied in tool arguments")

        try:
            validated = tool.args_model.model_validate(arguments)
        except ValidationError as exc:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", "Schema validation failed")
            return _error_response(req_id, INVALID_PARAMS, str(exc))

        if tool.side_effect and not ctx.allow_side_effects:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", "Side effects disabled in read-only mode")
            return _error_response(req_id, POLICY_DENIED, f"Tool '{tool.name}' denied in read-only mode")

        if tool.requires_approval and tool.name not in ctx.approved_tools:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", "Missing explicit approval")
            return _error_response(req_id, POLICY_DENIED, f"Tool '{tool.name}' requires explicit approval")

        try:
            output = self._run_tool(tool, validated, ctx)
        except ToolExecutionError as exc:
            self._record_audit(ctx, "tools/call", tool_name, "ALLOW", f"Tool error: {exc}")
            return _success_response(req_id, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        except _PolicyViolation as exc:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", str(exc))
            return _error_response(req_id, POLICY_DENIED, str(exc))
        except _BadParameters as exc:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", str(exc))
            return _error_response(req_id, INVALID_PARAMS, str(exc))
        except Exception:
            self._record_audit(ctx, "tools/call", tool_name, "DENY", "Internal error")
            return _error_response(req_id, INTERNAL_ERROR, "Internal tool execution error")

        self._record_audit(ctx, "tools/call", tool_name, "ALLOW", "Executed")
        text = output if isinstance(output, str) else json.dumps(output)
        return _success_response(req_id, {"content": [{"type": "text", "text": text}], "isError": False})

    def _dispatch_resource_read(self, req_id: Any, params: dict[str, Any], ctx: CallerContext) -> dict[str, Any]:
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            self._record_audit(ctx, "resources/read", "<invalid>", "DENY", "Invalid uri")
            return _error_response(req_id, INVALID_PARAMS, "Invalid resources/read uri")

        parts = urlsplit(uri)
        if parts.scheme != "mcp" or parts.netloc != ctx.tenant_id:
            self._record_audit(ctx, "resources/read", uri, "DENY", "Cross-tenant or invalid resource URI")
            return _error_response(req_id, POLICY_DENIED, "Access denied for resource URI")

        rel_path = parts.path.lstrip("/")
        try:
            target = self._confine_tenant_path(ctx, rel_path)
            raw = target.read_bytes()
            if len(raw) > self._max_bytes:
                raise _PolicyViolation(f"Resource exceeds max_bytes={self._max_bytes}")
            sanitized = _sanitize_untrusted(raw.decode("utf-8"), source=uri)
        except _PolicyViolation as exc:
            self._record_audit(ctx, "resources/read", uri, "DENY", str(exc))
            return _error_response(req_id, POLICY_DENIED, str(exc))
        except (ToolExecutionError, _BadParameters) as exc:
            self._record_audit(ctx, "resources/read", uri, "DENY", str(exc))
            return _error_response(req_id, INVALID_PARAMS, str(exc))
        except Exception:
            self._record_audit(ctx, "resources/read", uri, "DENY", "Internal error")
            return _error_response(req_id, INTERNAL_ERROR, "Failed to read resource")

        self._record_audit(ctx, "resources/read", uri, "ALLOW", "Read")
        return _success_response(
            req_id,
            {"contents": [{"uri": uri, "mimeType": "text/plain", "text": sanitized}]},
        )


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

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        raw_reply = self._transport(json.dumps(payload), self._ctx)
        if raw_reply is None:
            raise MCPRPCError(INTERNAL_ERROR, f"Empty response for method {method}")
        data = json.loads(raw_reply)
        if "error" in data:
            err = data["error"]
            raise MCPRPCError(err["code"], err["message"], err.get("data"))
        return dict(data["result"])

    def _notify(self, method: str) -> None:
        self._transport(json.dumps({"jsonrpc": "2.0", "method": method}), self._ctx)

    def initialize(
        self,
        client_name: str = "pyquest-boss-client",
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
        return list(self._request("tools/list")["tools"])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})

    def read_resource(self, uri: str) -> dict[str, Any]:
        return self._request("resources/read", {"uri": uri})
