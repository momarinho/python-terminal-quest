# PR Review: Auditing an MCP Server Diff

When reviewing a Pull Request that exposes backend capabilities through an MCP server, assume every tool argument can be influenced by **untrusted data** via Indirect Prompt Injection. In production, "model asks, host decides" means the PR must enforce deterministic boundaries rather than trusting model compliance or prompt warnings.

## FDE Production Framing & Definition of Done

Before approving an MCP server PR, verify the deployment's core safety invariants:
- **0 unvalidated tool calls**: All inputs use strict Pydantic validation (`ConfigDict(extra="forbid")`), bounded sizes, and type constraints.
- **Tenant & identity isolation**: Credentials are narrow-scoped or bound exclusively to verified `CallerContext` identity—never model-supplied `tenant_id`.
- **Egress & filesystem confinement**: Outbound URLs enforce DNS-resolved IP allowlists and `max_bytes` caps; returned external text is sanitized and delimited.
- **Irreversible action gating + auditability**: Destructive mutations require explicit host/human approval and emit structured allow/deny audit records.

## Security Checklist for MCP Server PRs

1. **Excessive Agency & Destructive Operations**:
   - Destructive or mutating tools (`delete_*`, `purge_*`, `drop_*`) must never be registered and executed unconditionally alongside read-only tools.
   - Require explicit policy flags (read-only mode disabled) and explicit per-action approval from the host/human outside the LLM's argument payload.
2. **Confused Deputy Prevention (Tenant Isolation)**:
   - Never accept `tenant_id` or `role` from model-generated tool arguments when using a shared backend repository or global API key.
   - Bind `tenant_id` exclusively from the authenticated `CallerContext` / session token and filter every query and file root by that context.
3. **Strict Schemas, Constrained Shape & Bounded Payloads**:
   - Validate tool inputs with Pydantic `ConfigDict(extra="forbid")` rather than accepting raw `dict[str, Any]` or `extra="allow"`—otherwise unexpected fields slip into internal handlers. Remember that even strict schemas (or constrained decoding) only enforce *shape*, never authorization or SSRF safety.
   - Bound outbound fetches, file reads, and list queries with explicit byte/record limits (`max_bytes`, `max_limit`), SSRF validation, and untrusted-output sanitization to prevent memory exhaustion, internal network pivoting, and context-window poisoning.
4. **Deterministic Harness Hooks & Skill Isolation**:
   - Pair MCP servers with granular per-role tool permissions (`read_only=True` defaults), `PreToolUse` scope/policy guard hooks, `PostToolUse` sanitization/audit hooks, on-demand isolated skills (progressive context disclosure), and an independent read-only verification loop before merge or rollout.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
- [How do LLM guardrails work?](https://outcomeschool.com/blog/how-do-llm-guardrails-work)
