# Offline MCP Server & Client via JSON-RPC 2.0

The Model Context Protocol uses **JSON-RPC 2.0** messages over a transport such as `stdio` or `Streamable HTTP`. In production, an AI **Host** maintains dedicated 1:1 **Clients** connected to self-describing **Servers**, collapsing `M x N` bespoke tool integrations into `M + N` standardized adapters. Building the protocol layer directly in Python—with an injectable `transport(raw_json) -> str | None` callable—lets you verify handshake gates, capability discovery, tool calls, resource reads, and error separation deterministically without subprocesses or sockets.

## FDE Framing: Transport Trade-Offs, Lifecycle Gates & Error Separation

- **`stdio` vs. `Streamable HTTP`**: `stdio` spawns a local subprocess with tight machine/process isolation, whereas `Streamable HTTP` serves shared remote deployments (and introduces network, auth, and indirect-injection risk from external data sources). Regardless of transport, the JSON-RPC 2.0 state machine remains identical.
- **Why the `initialize` gate matters**: A server must reject `tools/list`, `tools/call`, and `resources/read` before capability negotiation (`initialize`) completes. Allowing pre-handshake execution bypasses version/capability checks and breaks deterministic auditability.
- **Protocol errors vs. application-level `isError: True`**: JSON-RPC protocol errors (`-32700`, `-32600`, `-32601`, `-32602`, `-32603`) signal malformed framing, invalid schemas, unknown methods, or server crashes. By contrast, when a schema-valid tool call encounters a recoverable domain/upstream failure (for example, an upstream ticket ID is missing or a downstream API returns 503), the MCP Tools specification models it as a normal JSON-RPC `"result"` with `"isError": True` so the model/host can inspect the diagnostic text and recover instead of treating the transport as broken.
- **Untrusted server warning**: Because MCP servers execute real code (locally via `stdio` or remotely over HTTP), never connect an untrusted server to a privileged host session without process sandboxing and capability review.

## Behavioral Contract & Invariants (`mcp_runtime.py`)

### Protocol Constants, Dataclasses & Exceptions
- Error codes: `PARSE_ERROR = -32700`, `INVALID_REQUEST = -32600`, `METHOD_NOT_FOUND = -32601`, `INVALID_PARAMS = -32602`, `INTERNAL_ERROR = -32603`.
- `PROTOCOL_VERSION = "2024-11-05"`: wire revision pinned for `initialize` compatibility with baseline MCP clients while aligning `tools` and `resources` semantics and `isError` behavior with the `2026-07-28` MCP specification.
- `MCPRPCError(code: int, message: str, data: Any = None)`: raised by `MCPClient` whenever the server returns a JSON-RPC `"error"` object.
- `ToolExecutionError(Exception)`: raised by a tool handler to signal a recoverable application-level failure (`"isError": True`) rather than a JSON-RPC protocol error.
- `RegisteredTool(name, description, input_schema, handler)` and `RegisteredResource(uri, name, mime_type, reader)`.

### `MCPServer` Invariants
- Registration: `register_tool(name, description, input_schema, handler)` and `register_resource(uri, name, mime_type, reader)` store tool and resource definitions in insertion order.
- Wire framing (`handle_raw(raw_payload: str) -> str | None` and `handle_request(request: Any) -> dict[str, Any] | None`):
  - **Malformed JSON**: unparseable input MUST yield a serialized JSON-RPC error with code `PARSE_ERROR` (`-32700`) and `"id": None`.
  - **Envelope validation**: non-object payloads, `jsonrpc != "2.0"`, or missing/blank string `method` MUST yield `INVALID_REQUEST` (`-32600`) preserving `"id"` if present (otherwise `None`). Non-dict `params` (when provided and not `None`) MUST yield `INVALID_PARAMS` (`-32602`).
  - **Notification silence**: valid JSON-RPC notifications (messages omitting `"id"`, including `"notifications/initialized"`) MUST produce `None` (no wire response). When `"notifications/initialized"` includes an `"id"`, it returns `{}`.
  - **Lifecycle gate**: `initialized` starts `False`. `"initialize"` sets `initialized = True` and returns `{"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": server.name, "version": server.version}}`. Calling `"tools/list"`, `"tools/call"`, or `"resources/read"` before initialization MUST fail with `INVALID_REQUEST` (`-32600`). Unrecognized methods MUST fail with `METHOD_NOT_FOUND` (`-32601`).
- Capability discovery (`"tools/list"`): returns `{"tools": [{"name": ..., "description": ..., "inputSchema": ...}, ...]}`.
- Tool invocation (`"tools/call"`):
  - **Parameter & lookup validation**: requires a non-blank string `params["name"]` and `dict` `params["arguments"]` (default `{}`); unknown tool names or invalid parameter shapes fail with `INVALID_PARAMS` (`-32602`).
  - **Pre-handler schema gate**: `MCPServer` MUST validate `arguments` against `tool.input_schema` **before** invoking `tool.handler`—requiring all fields listed in `input_schema.get("required", [])` and verifying declared `properties` types (`"string"`, `"integer"`, `"number"`, `"boolean"`, `"array"`, `"object"`, `"null"`). Note the JSON Schema invariant that Python `bool` MUST NOT satisfy `"integer"` or `"number"`. Schema violations fail with `-32602` without calling `tool.handler`.
  - **Execution error boundaries**:
    - `ToolExecutionError` raised by `tool.handler` MUST return a JSON-RPC `"result"` (no `"error"` object) of shape `{"content": [{"type": "text", "text": str(exc)}], "isError": True}`.
    - `(ValueError, TypeError, KeyError)` raised by `tool.handler` maps to `INVALID_PARAMS` (`-32602`).
    - Any other unexpected `Exception` maps to `INTERNAL_ERROR` (`-32603`).
    - Successful handler returns produce `{"content": [{"type": "text", "text": text}], "isError": False}` (JSON-serializing non-`str` return values).
- Resource reading (`"resources/read"`): requires non-blank string `params["uri"]`; unknown URIs fail with `-32602`; reader exceptions fail with `-32603`; valid reads return `{"contents": [{"uri": uri, "mimeType": ..., "text": ...}]}`.

### `MCPClient` Contract
- Constructed with `transport: Callable[[str], str | None]` (e.g., `server.handle_raw`).
- Assigns monotonically increasing integer `"id"` values to requests, raises `MCPRPCError` when `"error"` is present (or on `None` reply to a request), and returns `"result"` directly (preserving `isError: True` results without raising).
- `initialize(client_name="pyquest-client", client_version="1.0.0") -> dict[str, Any]`: executes `"initialize"` and sends `"notifications/initialized"` as a notification (omitting `"id"`), returning the initialize result.
- `list_tools() -> list[dict[str, Any]]`, `call_tool(name, arguments=None) -> dict[str, Any]`, `read_resource(uri) -> dict[str, Any]`.

## Recommended FDE Reading

- [MCP Tools Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [MCP Resources Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)
- [How does Function Calling work in LLMs?](https://outcomeschool.com/blog/how-does-function-calling-work-in-llms)
