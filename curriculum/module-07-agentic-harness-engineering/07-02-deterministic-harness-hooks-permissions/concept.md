# Deterministic Harness: Hooks, Permissions & Progressive Skill Disclosure

A coding or operations agent should never call tools raw. Instead, every tool invocation passes through a **deterministic harness** that enforces identity, policy, hooks, and context hygiene.

## Core Contracts in `harness_engine.py`

### 1. `HarnessPolicyError` & `HookDecision`
- `HarnessPolicyError(Exception)` is raised whenever a tool is unknown, an alias is invalid/cyclic, a `PathPolicy` or `CommandPolicy` check fails, or a `PreToolUse` hook returns `action="deny"`.
- `HookDecision(action: Literal["allow", "deny", "rewrite"], reason: str = "", rewritten_args: dict[str, Any] | None = None)` is returned by `PreToolUse` hooks (`Callable[[str, dict[str, Any]], HookDecision]`).
- `PostToolUse` hooks (`Callable[[str, dict[str, Any], Any], Any]`) receive `(canonical_tool_name, args, output)` and return the transformed/redacted output.

### 2. `PathPolicy` & `CommandPolicy`
- **`PathPolicy(allowed_roots: tuple[Path, ...], denied_patterns: tuple[str, ...] = (".env", ".git", "id_rsa"))`**:
  - `validate(raw_path: str) -> Path` resolves `Path(raw_path).resolve()` (preventing `../` traversal), verifies the resolved path is relative to at least one resolved `allowed_roots` entry, and rejects any path whose parts or filename match `denied_patterns` (via `fnmatch` or exact part match).
- **`CommandPolicy(allowed_commands: frozenset[str], denied_tokens: tuple[str, ...] = ("&&", "||", ";", "|", ">", "<", "`", "$(", "rm ", "sudo"))`**:
  - `validate(command: str) -> list[str]` rejects blank commands and any command containing `denied_tokens`, parses tokens with `shlex.split(command)`, and verifies the base command (`Path(parts[0]).name`) is in `allowed_commands`.

### 3. `SkillRegistry` (3-Level Progressive Disclosure)
- `SkillSpec(name, description, triggers, instructions, scripts={})`
- `list_catalog()` (**Level 1**): returns `[{"name": ..., "description": ..., "triggers": ...}]` without `instructions` or `scripts`.
- `match_skills(query: str) -> list[str]`: returns skill names whose `triggers` or `name` match `query` case-insensitively.
- `load_skill(name: str)` (**Level 2**): returns `{"name": ..., "description": ..., "instructions": ..., "available_scripts": sorted(scripts.keys())}` (raises `KeyError` if missing).
- `load_script(skill_name: str, script_name: str) -> str` (**Level 3**): returns the script source (raises `KeyError` if missing).

### 4. `HarnessEngine`
- `resolve_tool_name(name: str) -> str` resolves `aliases` **before** hooks or policies run (raising `HarnessPolicyError` on alias cycles or unregistered tools).
- `execute(tool_name: str, args: dict[str, Any]) -> dict[str, Any]`:
  1. Canonicalize `tool_name` via `resolve_tool_name`.
  2. Run `PreToolUse` hooks in order (`deny` -> record `"denied"` in `audit_log` and raise `HarnessPolicyError`; `rewrite` -> replace current args).
  3. Enforce `path_policy` (if `path_arg` set on tool) and `command_policy` (if `command_arg` set on tool), recording `"denied"` in `audit_log` before raising `HarnessPolicyError`.
  4. Invoke the tool handler, run `PostToolUse` hooks in order, append `"ok"` to `audit_log`, and return `{"tool": canonical_name, "output": output}`.
