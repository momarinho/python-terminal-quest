# PR Review: Agent & MCP Security, Context Hygiene & HITL

When reviewing agent and MCP pull requests, look past whether the happy path works—audit the **trust boundaries** and **blast radius**:

1. **Confused Deputy (`ASI03`)**: Never let a tool accept `tenant_id` from model-generated arguments and pass it to a shared admin credential. Derive tenant identity exclusively from the authenticated server-side `CallerContext`.
2. **Excessive Agency & Missing HITL (`LLM03` / `ASI02`)**: Irreversible or destructive operations (workspace deletion, refunds, external writes) must require deterministic policy approval / Human-in-the-Loop (HITL) checkpointing—not unconditional execution or a polite system-prompt instruction.
3. **Permissive Schemas & Unbounded Payloads (`extra="allow"`, raw fetches, unbounded history dumps)**:
   - Tool input schemas must use `ConfigDict(extra="forbid")` and explicit bounds.
   - Outbound fetches must enforce SSRF IP/domain checks, byte caps, and output sanitization.
   - Sub-agent handoffs and memory must pass compact, trimmed DTOs—never dump an unbounded raw conversation transcript into every worker or tool call.
4. **Deterministic Harness Hooks**: Enforce `PreToolUse` policy checks and `PostToolUse` sanitization/audit logging in code, and verify with an independent read-only check.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
- [What is Harness Engineering?](https://outcomeschool.com/blog/harness-engineering-in-ai)
