# Strict Tool Registry, Read-Only Policies & Tenant Scoping

Exposing an MCP tool without strict input validation and policy boundaries invites **Excessive Agency** (the model invokes destructive operations unchecked) and **Confused Deputy** attacks (the model supplies another tenant's `tenant_id` in tool arguments).

## Contract (`registry.py`)

### Exceptions & Context
- `ToolPolicyError(PermissionError)`: raised on tenant spoofing, missing `tenant_id`, read-only mode violations, or missing explicit approval.
- `ToolValidationError(ValueError)`: raised when tool arguments fail Pydantic validation or are not a `dict`.
- `UnknownToolError(LookupError)`: raised when invoking an unregistered tool name.
- `CallerContext(tenant_id: str, actor_id: str, allow_side_effects: bool = False, approved_tools: frozenset[str] = frozenset())`
- `ToolSpec(name, description, args_model, handler, side_effect=False, requires_approval=False)`

### `StrictToolRegistry`
- `register(spec: ToolSpec) -> None`:
  - Must enforce `spec.args_model.model_config.get("extra") == "forbid"`, raising `ValueError` otherwise so permissive models cannot enter the registry.
- `list_tools(*, read_only: bool = False) -> list[dict[str, Any]]`:
  - Returns `[{"name", "description", "side_effect", "requires_approval", "input_schema"}]` using `spec.args_model.model_json_schema()`.
  - When `read_only=True`, exclude tools with `side_effect=True`.
- `invoke(name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any`:
  1. Require non-blank `ctx.tenant_id` (else `ToolPolicyError`).
  2. Look up `name` (else `UnknownToolError`).
  3. Require `isinstance(raw_args, dict)` (else `ToolValidationError`).
  4. Reject `"tenant_id"` or `"actor_id"` inside `raw_args` immediately with `ToolPolicyError`.
  5. Validate `raw_args` via `spec.args_model.model_validate(raw_args)`, converting `pydantic.ValidationError` into `ToolValidationError`.
  6. If `spec.side_effect` and not `ctx.allow_side_effects`, raise `ToolPolicyError`.
  7. If `spec.requires_approval` and `spec.name not in ctx.approved_tools`, raise `ToolPolicyError`.
  8. Execute `spec.handler(validated_args, ctx)`.

### Multi-Tenant Note Tools (`build_notes_registry(store)`)
Register three tools backed by `TenantNoteStore` (each Pydantic arg model using `ConfigDict(extra="forbid")` and `min_length=1` strings):
- `get_note(note_id: str)` — `side_effect=False, requires_approval=False`: reads only from `ctx.tenant_id` (raises `KeyError` when missing or owned by another tenant) and returns `{"note_id": note_id, "content": content}`.
- `append_note(note_id: str, content: str)` — `side_effect=True, requires_approval=False`: writes/appends under `ctx.tenant_id` and returns `{"note_id": note_id, "content": updated_content}`.
- `delete_note(note_id: str)` — `side_effect=True, requires_approval=True`: deletes only under `ctx.tenant_id` (raises `KeyError` if absent for that tenant) and returns `{"note_id": note_id, "deleted": True}`.
