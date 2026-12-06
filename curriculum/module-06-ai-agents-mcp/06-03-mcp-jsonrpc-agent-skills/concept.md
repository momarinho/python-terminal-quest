# Offline MCP Server/Client & Agent Skills Progressive Loader

While **MCP supplies tool and resource reach** over JSON-RPC 2.0, **Agent Skills (`SKILL.md`) supply progressive-disclosure workflow know-how** so the model does not drown in upfront prompt bloat.

## 1. Offline MCP Server & Client (JSON-RPC 2.0)

- **Lifecycle**: `MCPClient.initialize()` sends `"initialize"` and then `"notifications/initialized"` (notification with no `"id"`, returning `None`). Calling `"tools/list"`, `"tools/call"`, or `"resources/read"` before `"initialize"` returns `-32600` (`INVALID_REQUEST`).
- **Standard JSON-RPC 2.0 error codes**:
  - `PARSE_ERROR = -32700` (malformed JSON)
  - `INVALID_REQUEST = -32600` (missing `"jsonrpc": "2.0"`, bad structure, or uninitialized)
  - `METHOD_NOT_FOUND = -32601`
  - `INVALID_PARAMS = -32602` (unknown tool/resource, missing required arg, or type mismatch)
  - `INTERNAL_ERROR = -32603`
- **Tool Execution (`tools/call`)**:
  - Validates required fields and JSON schema types against `inputSchema`.
  - If a handler raises `ToolExecutionError`, return a JSON-RPC **success** response with `{"content": [{"type": "text", "text": str(exc)}], "isError": True}` so the LLM can recover.
  - Otherwise return `{"content": [{"type": "text", "text": text}], "isError": False}`.
- **Resources (`resources/read`)**:
  - Returns `{"contents": [{"uri": uri, "mimeType": resource.mime_type, "text": text}]}` or `-32602` if unknown.
- **`MCPClient`**: Wraps `transport(raw_json) -> str | None`, auto-increments `"id"`, and raises `MCPRPCError(code, message, data)` on JSON-RPC error responses.

## 2. Agent Skills Progressive Disclosure (`SkillLoader`)

`SkillLoader(skills_root: Path)` implements the 3-level progressive disclosure pattern:
1. **Level 1 (`discover_skills() -> list[SkillMetadata]`)**: Scans immediate subdirectories containing `SKILL.md`, parses YAML frontmatter (`name`, `description`), and returns `SkillMetadata` sorted by `name` without loading bodies into context.
2. **Level 2 (`load_skill_body(name: str) -> str`)**: Loads only the markdown body after the closing `---` frontmatter delimiter for the matched skill. Raises `SkillNotFoundError` if missing.
3. **Level 3 (`load_reference(name: str, relative_path: str) -> str`)**: Resolves `relative_path` inside that skill's directory, verifies `resolved.is_relative_to(skill_dir.resolve())` (raising `SkillPathError` on traversal/symlink escape), and returns the auxiliary file contents.

## Recommended FDE Reading

- [MCP Architecture Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/architecture)
- [MCP Tools Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [What are Agent Skills?](https://outcomeschool.com/blog/what-are-agent-skills)
