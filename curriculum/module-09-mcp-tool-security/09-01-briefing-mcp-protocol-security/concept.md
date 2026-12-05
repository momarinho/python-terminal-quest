# Briefing: Model Context Protocol (MCP) & Tool Security

The **Model Context Protocol (MCP)** standardizes how AI hosts and clients connect to external context and capabilities using **JSON-RPC 2.0** messages rather than ad-hoc `M x N` glue code.

## 1. FDE Production Framing: "Model Asks, Host Decides"

Enterprise teams often assume an LLM or MCP server "runs tools safely by itself." In production AI engineering, you must enforce a strict separation of power:

- **Probabilistic intent vs. deterministic execution**: In the multi-turn function-calling loop (`user` -> structured tool request -> host executes -> `tool` result appended -> model resumes), the model only emits *structured intent* (`name` + JSON `arguments`). Deterministic host and server code owns schema validation, caller authentication, policy enforcement, and side effects.
- **Why prompt defenses alone fail**: Unlike SQL injection—where a strict grammar and prepared statements guarantee code/data separation—LLMs process system instructions, user messages, and retrieved tool outputs in one flat token stream. Shift the security goal from "make the prompt unhackable" to **"assume the model can be tricked and cap blast radius in code."**
- **Customer Definition of Done (DoD)**:
  - **0 unvalidated tool calls**: 100% of `tools/call` payloads pass strict schema validation before reaching handlers.
  - **Tenant & identity isolation**: Authorization derives solely from server-side caller identity, never model-supplied arguments.
  - **Egress & filesystem confinement**: Outbound URLs and file reads are bounded to allowlisted IPs and confined directories.
  - **Irreversible action gating + auditability**: Destructive writes require explicit out-of-band approval and produce structured audit logs within agreed p95 latency and false-positive budgets.

## 2. MCP Architecture & JSON-RPC 2.0 Framing

An MCP deployment separates three roles:
- **Host**: The user-facing AI application managing LLM turns, approval UX, and security policies.
- **Client**: A 1:1 protocol session inside the host talking to one MCP server.
- **Server**: A focused process exposing self-describing capabilities over JSON-RPC 2.0 (`stdio` for local process isolation, or `Streamable HTTP` for shared remote deployments).

Every JSON-RPC 2.0 request carries `{"jsonrpc": "2.0", "id": ..., "method": "...", "params": {...}}`. Notifications (such as `notifications/initialized`) omit `"id"` and expect **no response**. Standard JSON-RPC 2.0 error codes must be returned cleanly:
- `-32700`: Parse error (malformed JSON)
- `-32600`: Invalid Request (missing `jsonrpc: "2.0"`, bad structure, or calling before `initialize`)
- `-32601`: Method not found
- `-32602`: Invalid params (missing/wrong arguments, unknown tool name or resource URI)
- `-32603`: Internal error

MCP servers expose three core primitives:
1. **Tools** (`tools/list`, `tools/call`): Model-invoked executable actions that may read data or trigger side effects.
2. **Resources** (`resources/list`, `resources/read`): Application-controlled read-only context identified by URI (e.g., `mcp://tenant-a/runbook.md`).
3. **Prompts** (`prompts/list`, `prompts/get`): User-controlled reusable prompt templates.

## 3. Primary MCP Security Risks & Failure Modes

Connecting an LLM to tools turns probabilistic text generation into real execution:
- **Excessive Agency**: Granting destructive tools (`delete_records`, `run_sql`) without read-only defaults, least-privilege schemas, or explicit human/policy approval—or relying on system-prompt promises (`"never refund > $50"`) instead of deterministic code gates.
- **Confused Deputy**: The MCP server holds high-privilege credentials and trusts an LLM-supplied `tenant_id` instead of binding authorization to the authenticated caller session.
- **Indirect Prompt Injection & Untrusted Server Risks**: Malicious instructions hidden inside fetched web pages, issue trackers, emails, or tool metadata hijack the model into exfiltrating secrets or calling unintended tools. Meanwhile, untrusted local/third-party MCP servers execute real code with host privileges. Because soft prompt rules and delimiters are probabilistic, deterministic validation, egress/path confinement, and approval gates inside the host/server boundary are mandatory.

## 4. Production Agent Harness Engineering

Wrapping an MCP runtime inside a production **agent harness** enforces four deterministic control layers around every model turn:
- **Granular Tool Permissions**: Bind each task or worker to a least-privilege allowlist (`read_only=True` by default) rather than exposing write/delete tools globally.
- **`PreToolUse` / `PostToolUse` Guard Hooks**: Intercept tool calls *before* execution (`PreToolUse`) to validate workspace/path scope, tenant context, and policy flags deterministically, and *after* execution (`PostToolUse`) to strip zero-width obfuscation, redact PII/secrets, wrap untrusted outputs, and emit audit records.
- **On-Demand Isolated Skills (Progressive Context Disclosure)**: Load specialized domain playbooks/skills dynamically only when a task requires them instead of dumping every policy and schema into the root system prompt (preventing instruction dilution and token bloat).
- **Independent Read-Only Verification Loops**: Separate mutating execution from a final read-only verifier (with write tools disabled) that runs objective checks (`ruff`, `pytest`, schema invariants) before accepting task completion.

## Recommended FDE Reading

- [MCP Architecture Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/architecture)
- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
- [What is MCP (Model Context Protocol)?](https://outcomeschool.com/blog/what-is-mcp-model-context-protocol)
