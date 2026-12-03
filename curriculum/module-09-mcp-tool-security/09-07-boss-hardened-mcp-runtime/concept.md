# Boss Fight: Hardened Offline MCP Server & Client Runtime

Integrate every security and protocol primitive from Module 9 into a multi-tenant, 100% offline **Hardened MCP Server & Client Runtime**.

## Contract (`hardened_mcp.py`)

### Error Codes & Types
- Standard JSON-RPC 2.0 codes: `PARSE_ERROR = -32700`, `INVALID_REQUEST = -32600`, `METHOD_NOT_FOUND = -32601`, `INVALID_PARAMS = -32602`, `INTERNAL_ERROR = -32603`, plus `POLICY_DENIED = -32001` and `PROTOCOL_VERSION = "2024-11-05"`.
- `MCPRPCError(code, message, data=None)` raised by `HardenedMCPClient`.
- `CallerContext(tenant_id, actor_id, allow_side_effects=False, approved_tools=frozenset())`.
- `AuditEvent(timestamp, tenant_id, actor_id, method, target, decision, reason)` (`decision` is `"ALLOW"` or `"DENY"`).

### `HardenedMCPServer`
Constructed with `base_dir: Path`, `resolver`, `fetcher`, `clock=None`, `max_bytes=16_384`, `max_redirects=3`:
- `handle_raw(raw_payload: str, ctx: CallerContext) -> str | None`:
  - Returns `-32700` on invalid JSON; returns `None` for valid notifications (e.g. `notifications/initialized` without `"id"`).
  - Enforces `"initialize"` before `"tools/list"`, `"tools/call"`, or `"resources/read"` (`-32600` if uninitialized).
  - Rejects blank `ctx.tenant_id` with `-32001` (`POLICY_DENIED`).
- `tools/list`:
  - Hides side-effect tools when `ctx.allow_side_effects` is `False`; exposes all registered tools when `True`.
- Built-in Tools (all Pydantic models with `ConfigDict(extra="forbid")`):
  1. `read_tenant_doc(relative_path)` (`side_effect=False`): path-confined inside `base_dir / ctx.tenant_id` (rejects `..`, `\x00`, absolute paths, symlinks, non-`.txt/.md/.json` extensions -> `-32001`; missing file -> `-32602`), enforces `max_bytes`, sanitizes indirect prompt injections and wraps output in `<untrusted_data source="file:...">`.
  2. `fetch_external_doc(url)` (`side_effect=False`): SSRF-guarded (`https` only, no embedded credentials, DNS resolved via `resolver`, unwraps `ipv4_mapped`, rejects private/loopback/link-local/multicast/reserved/unspecified, re-validates `{301,302,303,307,308}` redirects via `urljoin` before fetching -> `-32001`), enforces `max_bytes`, sanitizes and wraps in `<untrusted_data source="http:...">`.
  3. `purge_tenant_doc(relative_path, reason)` (`side_effect=True, requires_approval=True`): requires `ctx.allow_side_effects` AND `"purge_tenant_doc" in ctx.approved_tools` (else `-32001`), path-confined inside `base_dir / ctx.tenant_id`, unlinks target file, returns `{"deleted": relative_path, "tenant_id": ctx.tenant_id}`.
- Schema & Confused Deputy Rules on `tools/call`:
  - `"tenant_id"` or `"actor_id"` inside `arguments` -> `-32001` (`POLICY_DENIED`).
  - Unknown tool or Pydantic `ValidationError` -> `-32602` (`INVALID_PARAMS`).
- `resources/read`:
  - Expects `uri` formatted as `mcp://<tenant_id>/<relative_path>`. Cross-tenant `netloc != ctx.tenant_id` or non-`mcp` scheme -> `-32001`. Otherwise performs the same confined file read & sanitization and returns `{"contents": [{"uri": uri, "mimeType": "text/plain", "text": ...}]}`.
- Audit Trail (`server.audit_log -> tuple[AuditEvent, ...]`):
  - Record an `AuditEvent` (`"ALLOW"` or `"DENY"`) for every `tools/call` and `resources/read` invocation.

### `HardenedMCPClient(transport, ctx)`
- `transport: Callable[[str, CallerContext], str | None]`
- Methods: `initialize()`, `list_tools()`, `call_tool(name, arguments=None)`, `read_resource(uri)`.
