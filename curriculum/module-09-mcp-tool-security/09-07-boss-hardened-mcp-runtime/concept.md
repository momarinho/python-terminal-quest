# Boss Fight: Hardened Offline MCP Server & Client Runtime

Integrate every security and protocol primitive from Module 9 into a multi-tenant, 100% offline **Hardened MCP Server & Client Runtime**.

## FDE Production Framing: Defense-in-Depth & Capability Governance

This Boss Fight implements the complete production Definition of Done for a multi-tenant MCP runtime under the **"Model asks, host decides"** boundary:
1. **Protocol lifecycle & error separation**: Enforce JSON-RPC 2.0 framing and `initialize` capability negotiation before any tool or resource call, separating protocol/policy denials (`-32600`, `-32602`, `-32001`, `-32603`) from recoverable application-level tool failures (`isError: True`).
2. **Strict schemas + server-bound identity**: Constrain tool payloads with `ConfigDict(extra="forbid")` (recognizing that input shape never replaces authorization) and bind tenant isolation exclusively to `CallerContext`—never permitting `tenant_id` or `actor_id` in tool arguments.
3. **Least-privilege capability exposure & approval gates**: Hide side-effect tools when `allow_side_effects=False` and require explicit `approved_tools` confirmation for destructive mutations. Compare this with **Agent Skills (`SKILL.md`)**, where **MCP supplies tool reach** and **Skills supply progressive-disclosure workflow know-how** (Level 1 `name`/`description` metadata -> Level 2 instructions -> Level 3 scripts/docs); in both systems, unreviewed scripts or overly broad tool exposure create supply-chain and agency risk.
4. **Confinement, CLI safety & layered guardrails**: Enforce DNS-resolved SSRF checks, symlink-safe path confinement, CLI argument/flag-injection guards (`--` option termination), `max_bytes` caps, and obfuscation-aware spotlighting/sanitization. Know when to scale complexity: deterministic gates + `CallerContext` cover most internal tooling cleanly, reserving **Dual-LLM / CaMeL** isolation (Privileged Planner vs. tool-less Quarantined Reader) for workflows mixing untrusted external ingestion with high-impact actions.
5. **Auditability & continuous tuning**: Log every `ALLOW` and `DENY` decision in `AuditEvent` records so teams can investigate incidents, tune guardrail false positives, and monitor poisoning or drift in production.

## Behavioral Contract & Invariants (`hardened_mcp.py`)

### Error Codes, Exceptions & Core Types
- Constants: `PARSE_ERROR = -32700`, `INVALID_REQUEST = -32600`, `METHOD_NOT_FOUND = -32601`, `INVALID_PARAMS = -32602`, `INTERNAL_ERROR = -32603`, `POLICY_DENIED = -32001`, `PROTOCOL_VERSION = "2024-11-05"`.
- `MCPRPCError(code, message, data=None)`: raised by `HardenedMCPClient` when a JSON-RPC response contains `"error"`.
- `ToolExecutionError(Exception)`: raised for recoverable application-level tool failures (such as a missing file/directory inside a confined workspace, HTTP status `>= 400`, or an operational `cmd_runner` failure) that map to `"isError": True` inside a normal JSON-RPC `"result"`.
- `CallerContext(tenant_id, actor_id, allow_side_effects=False, approved_tools=frozenset())`.
- `AuditEvent(timestamp, tenant_id, actor_id, method, target, decision, reason)` (`decision` is `"ALLOW"` or `"DENY"`).

### `HardenedMCPServer` Invariants
Constructed with `*, base_dir: Path, resolver, fetcher, cmd_runner=None, clock=None, max_bytes=16_384, max_redirects=3` (defaulting `cmd_runner` to `" ".join(argv)` and `clock` to UTC ISO-8601):
- **Framing & lifecycle gate (`handle_raw(raw_payload: str, ctx: CallerContext) -> str | None`)**:
  - Invalid JSON returns `PARSE_ERROR` (`-32700`, `id: None`); invalid envelopes return `INVALID_REQUEST` (`-32600`); non-dict `params` returns `INVALID_PARAMS` (`-32602`); unrecognized methods return `METHOD_NOT_FOUND` (`-32601`); valid notifications omitting `"id"` (e.g., `notifications/initialized`) MUST return `None`.
  - `"tools/list"`, `"tools/call"`, and `"resources/read"` MUST fail with `-32600` before `"initialize"` succeeds.
  - Blank `ctx.tenant_id` MUST fail with `POLICY_DENIED` (`-32001`) and record a `"DENY"` audit event for `tools/call` and `resources/read`.
- **Least-privilege discovery (`tools/list`)**:
  - Returns `{"tools": [{"name", "description", "sideEffect", "requiresApproval", "inputSchema"}, ...]}`.
  - Side-effect tools (`side_effect=True`) MUST be excluded whenever `ctx.allow_side_effects` is `False`.
- **Built-in Tools & Security Gates (`tools/call`)**:
  All tool input models MUST enforce `ConfigDict(extra="forbid")`, non-empty fields, and **zero** identity fields (`"tenant_id"` or `"actor_id"` inside `arguments` -> `POLICY_DENIED -32001`; unknown tools or `ValidationError` -> `INVALID_PARAMS -32602`):
  1. `read_tenant_doc(relative_path)` (`side_effect=False, requires_approval=False`): path-confined inside `base_dir / ctx.tenant_id` (rejecting `..`, `\x00`, absolute paths, symlinks, non-`.txt/.md/.json` extensions, and `max_bytes` overflow with `-32001`; missing confined files yield `isError: True`), sanitized and wrapped in `<untrusted_data source="file:{relative_path}">`.
  2. `fetch_external_doc(url)` (`side_effect=False, requires_approval=False`): HTTPS-only, no embedded credentials, DNS-verified via `resolver` (unwrapping `ipv4_mapped`, blocking private/loopback/link-local/multicast/reserved/unspecified/empty/invalid IPs), pre-validating every `{301, 302, 303, 307, 308}` redirect hop via `urljoin` up to `max_redirects` (violations -> `-32001`), bounded by `max_bytes`, and sanitized inside `<untrusted_data source="http:{host}">`. If the final response status is `>= 400`, return `isError: True` with the sanitized status/body.
  3. `purge_tenant_doc(relative_path, reason)` (`side_effect=True, requires_approval=True`, `reason` min length 3): requires `ctx.allow_side_effects` AND `"purge_tenant_doc" in ctx.approved_tools` (else `-32001`), path-confined inside `base_dir / ctx.tenant_id`, deletes the target file, and returns `{"deleted": relative_path, "tenant_id": ctx.tenant_id}`.
  4. `export_audit_bundle(pattern, target_dir)` (`side_effect=True, requires_approval=False`): requires `ctx.allow_side_effects` (else `-32001`), rejects blank/`\x00`/leading-`-` `pattern` or `target_dir` (CLI flag/argument-injection guard -> `-32001`), confines `target_dir` inside `base_dir / ctx.tenant_id` (missing or non-directory confined targets yield `isError: True`), executes `cmd_runner(["tar", "-czf", "audit.tar.gz", "--", pattern, str(resolved_dir)])`, and returns `{"argv": argv, "output": output, "tenant_id": ctx.tenant_id}`.
- **Protocol vs. `isError: True` vs. Audit invariants**:
  - Successful executions return `{"content": [{"type": "text", "text": text}], "isError": False}` (JSON-encoding non-`str` dicts) and record `AuditEvent(..., decision="ALLOW")`.
  - Recoverable operational tool failures (`ToolExecutionError`, missing confined tenant file/dir, or HTTP `>= 400`) return `{"content": [{"type": "text", "text": str(exc)}], "isError": True}` inside a JSON-RPC `"result"` and record `AuditEvent(..., decision="ALLOW")`.
  - Policy denials (`-32001`), parameter/schema errors (`-32602`), and unexpected handler crashes (`-32603`) return JSON-RPC `"error"` responses and record `AuditEvent(..., decision="DENY")`.
- **Resource reading (`resources/read`)**:
  - Requires `mcp://<tenant_id>/<relative_path>` with `netloc == ctx.tenant_id` (mismatch or invalid scheme -> `-32001`), applies the same tenant file confinement, `max_bytes`, and sanitization (`source=uri`), maps missing files to `-32602`, and returns `{"contents": [{"uri": uri, "mimeType": "text/plain", "text": sanitized}]}`.

### `HardenedMCPClient(transport, ctx)`
- `transport: Callable[[str, CallerContext], str | None]`
- Methods: `initialize(client_name="pyquest-boss-client", client_version="1.0.0")`, `list_tools()`, `call_tool(name, arguments=None)`, `read_resource(uri)`. Raises `MCPRPCError` only on JSON-RPC `"error"`, returning `"result"` directly (including `isError: True` payloads).

## Recommended FDE Reading

- [OWASP Securing Agentic Applications V2](https://genai.owasp.org/resource/securing-agentic-applications-v2/)
- [MCP Tools Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [What are Agent Skills?](https://outcomeschool.com/blog/what-are-agent-skills)
