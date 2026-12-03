# PR Review: Auditing an MCP Server Diff

When reviewing a Pull Request that exposes backend capabilities through an MCP server, assume every tool argument can be influenced by **untrusted data** via Indirect Prompt Injection.

## Security Checklist for MCP Server PRs

1. **Excessive Agency & Destructive Operations**:
   - Destructive or mutating tools (`delete_*`, `purge_*`, `drop_*`) must never be registered and executed unconditionally alongside read-only tools.
   - Require explicit policy flags (read-only mode disabled) and explicit per-action approval from the host/human outside the LLM's argument payload.
2. **Confused Deputy Prevention (Tenant Isolation)**:
   - Never accept `tenant_id` or `role` from model-generated tool arguments when using a shared backend repository or global API key.
   - Bind `tenant_id` exclusively from the authenticated `CallerContext` / session token and filter every query and file root by that context.
3. **Strict Schemas & Bounded Payloads**:
   - Validate tool inputs with Pydantic `ConfigDict(extra="forbid")` rather than accepting raw `dict[str, Any]` or `extra="allow"`—otherwise unexpected fields slip into internal handlers.
   - Bound outbound fetches, file reads, and list queries with explicit byte/record limits (`max_bytes`, `max_limit`) to prevent memory exhaustion and context-window flooding.
