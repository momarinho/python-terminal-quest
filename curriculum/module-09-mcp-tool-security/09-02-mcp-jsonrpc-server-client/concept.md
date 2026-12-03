# Offline MCP Server & Client via JSON-RPC 2.0

The Model Context Protocol uses **JSON-RPC 2.0** messages over a transport such as `stdio` or HTTP. Building the protocol layer directly in Python—with an injectable `transport(raw_json) -> str | None` callable—lets you test every handshake, tool call, resource read, and error path deterministically without subprocesses or sockets.

## Contract (`mcp_runtime.py`)

### Constants & Exception
- `PARSE_ERROR = -32700`, `INVALID_REQUEST = -32600`, `METHOD_NOT_FOUND = -32601`, `INVALID_PARAMS = -32602`, `INTERNAL_ERROR = -32603`
- `PROTOCOL_VERSION = "2024-11-05"`
- `MCPRPCError(code: int, message: str, data: Any = None)`: exception raised by `MCPClient` whenever the server returns a JSON-RPC `"error"` object.

### `MCPServer`
- `register_tool(name, description, input_schema, handler)` and `register_resource(uri, name, mime_type, reader)`.
- `handle_raw(raw_payload: str) -> str | None`:
  - Parse `raw_payload` with `json.loads`. On `json.JSONDecodeError`, return serialized error `-32700` with `id: None`.
  - Delegate to `handle_request`. Return `None` for valid notifications (requests without `"id"`), or `json.dumps(response)` otherwise.
- `handle_request(request: Any) -> dict[str, Any] | None`:
  - Reject non-dicts, `jsonrpc != "2.0"`, or missing/blank string `method` with `INVALID_REQUEST` (`-32600`).
  - Reject non-dict `params` (when provided and not `None`) with `INVALID_PARAMS` (`-32602`).
  - `"initialize"`: sets `server.initialized = True` and returns `{"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": ..., "version": ...}}`.
  - `"notifications/initialized"`: returns `None` when `"id"` is omitted (notification), or `{}` when `"id"` is present.
  - `"tools/list"`, `"tools/call"`, and `"resources/read"` require `server.initialized == True`, otherwise return `INVALID_REQUEST` (`-32600`).
  - `"tools/list"` returns `{"tools": [{"name": ..., "description": ..., "inputSchema": ...}, ...]}`.
  - `"tools/call"` validates `params["name"]` (non-empty `str`) and optional `params["arguments"]` (`dict`), maps unknown tools or `(ValueError, TypeError, KeyError)` from the handler to `-32602`, maps unexpected handler exceptions to `-32603`, and returns `{"content": [{"type": "text", "text": text}], "isError": False}` (using `json.dumps` if the handler returns a non-`str`).
  - `"resources/read"` validates `params["uri"]`, maps unknown URIs to `-32602` and reader exceptions to `-32603`, and returns `{"contents": [{"uri": uri, "mimeType": ..., "text": ...}]}`.
  - Unknown methods return `METHOD_NOT_FOUND` (`-32601`).

### `MCPClient`
- Initialized with `transport: Callable[[str], str | None]` (e.g. `server.handle_raw`).
- `initialize(client_name="pyquest-client", client_version="1.0.0")`: sends `"initialize"` request, then sends `"notifications/initialized"` (omitting `"id"`), and returns the initialize result.
- `list_tools() -> list[dict[str, Any]]`, `call_tool(name, arguments=None) -> dict[str, Any]`, `read_resource(uri) -> dict[str, Any]`.
