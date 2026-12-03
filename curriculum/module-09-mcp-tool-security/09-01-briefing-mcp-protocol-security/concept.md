# Briefing: Model Context Protocol (MCP) & Tool Security

The **Model Context Protocol (MCP)** standardizes how AI hosts and clients connect to external context and capabilities using **JSON-RPC 2.0** messages rather than ad-hoc glue code.

## 1. MCP Architecture & JSON-RPC 2.0 Framing

An MCP deployment separates three roles:
- **Host**: The user-facing AI application managing LLM turns and security policies.
- **Client**: A 1:1 protocol session inside the host talking to one MCP server.
- **Server**: A focused process exposing capabilities over JSON-RPC 2.0 (`stdio` or Streamable HTTP).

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

## 2. Primary MCP Security Risks

Connecting an LLM to tools turns probabilistic text generation into real execution:
- **Excessive Agency**: Granting destructive tools (`delete_records`, `run_sql`) without read-only defaults, least-privilege schemas, or explicit human/policy approval.
- **Confused Deputy**: The MCP server holds high-privilege credentials and trusts an LLM-supplied `tenant_id` instead of binding authorization to the authenticated caller session.
- **Indirect Prompt Injection & Tool Poisoning**: Malicious instructions hidden inside fetched web pages, documents, or tool metadata hijack the model into exfiltrating secrets or calling unintended tools. Because LLMs cannot reliably separate data from instructions, deterministic validation inside every tool boundary is mandatory.
