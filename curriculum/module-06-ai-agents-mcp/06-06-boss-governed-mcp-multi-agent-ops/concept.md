# Boss Fight: Governed MCP & Multi-Agent Customer Operations Runtime

Synthesize the full Module 6 production stack into a **Governed MCP & Multi-Agent Customer Operations Runtime** (`ops_runtime.py`).

## 1. Hardened Offline MCP Server (`HardenedMcpServer`)

- **JSON-RPC 2.0 Lifecycle**: Supports `initialize`, `tools/list`, `tools/call`, and `resources/read` bound to `CallerContext(tenant_id, actor_id, allow_side_effects=False, approved_tools=frozenset())`. Calling `tools/*` or `resources/read` before `initialize` returns `-32600` (`INVALID_REQUEST`).
- **Least-Privilege & Strict Schemas**:
  - Every `McpToolSpec.args_model` must set `ConfigDict(extra="forbid")`.
  - Reject `"tenant_id"` or `"actor_id"` inside `arguments` (`-32600`, Confused Deputy defense).
  - `tools/list` hides `side_effect=True` tools when `ctx.allow_side_effects` is `False`.
  - `tools/call` blocks `side_effect=True` tools when `ctx.allow_side_effects` is `False`, and blocks `requires_approval=True` tools when `tool_name` is not in `ctx.approved_tools`.
- **SSRF, Path Confinement & Injection Sanitization**:
  - `validate_external_url(url, dns_resolver)`: enforces `https://`, resolves host IPs via `dns_resolver`, unwraps `IPv6Address.ipv4_mapped`, and raises `SecurityGuardError` for private, loopback, link-local, multicast, or unspecified IPs (including `::ffff:169.254.169.254`).
  - `read_tenant_file(tenant_root, tenant_id, relative_path)`: resolves symlinks and raises `SecurityGuardError` if the target escapes `(tenant_root / tenant_id).resolve()`.
  - `sanitize_untrusted_text(raw_text, source)`: strips zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`), neutralizes `<untrusted_data` / `</untrusted_data>` tags, and wraps the result in `<untrusted_data source="...">\n...\n</untrusted_data>`.
- **Audit Trail**: Every `tools/call` and `resources/read` appends an `AuditEvent(tenant_id, actor_id, method, target, outcome)` (`"ALLOWED"`, `"BLOCKED"`, or `"ERROR"`) to `server.audit_log`.

## 2. Multi-Agent Runtime, Budgets & SQLite HITL (`CustomerOpsRuntime`)

- **`OpsBudget(max_steps, max_tokens, max_usd: Decimal)`**: Enforces step, token, and exact `Decimal` USD ceilings (`status="BUDGET_EXCEEDED"`).
- **Typed DTO Handoffs & Ping-Pong Detection**:
  - Supervisor emits `PlannerDecision(action="DELEGATE" | "HITL_TOOL" | "FINISH", ...)`.
  - `DELEGATE` builds a compact `WorkerHandoffDTO` (`scoped_facts` capped to 4 entries) and invokes the registered worker; detects consecutive duplicate `(worker, goal)` or alternating `A <-> B` ping-pong (`status="ESCALATED_PING_PONG"`).
- **Durable SQLite HITL Checkpointing (`SqliteOpsCheckpointStore`)**:
  - `HITL_TOOL` persists `OpsSnapshot(status="WAITING_APPROVAL", pending_action=PendingMcpAction(...))` in SQLite and pauses cleanly.
  - `resume(run_id, *, approve: bool)`: idempotent on repeated calls (`COMPLETED` + `approve=True` or `REJECTED` + `approve=False`). On `approve=True`, executes the pending MCP tool once (`executed_action_ids` guard) with `ctx` granting approval for that tool, then continues the supervisor loop until `COMPLETED`.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [Building effective agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [OWASP Securing Agentic Applications V2](https://genai.owasp.org/resource/securing-agentic-applications-v2/)
