# Strict Tool Registry, Read-Only Policies & Tenant Scoping

Exposing an MCP tool without strict input validation and policy boundaries invites **Excessive Agency** (the model invokes destructive operations unchecked) and **Confused Deputy** attacks (the model supplies another tenant's `tenant_id` in tool arguments).

## FDE Framing: Shape Validation vs. Authorization Gates

- **Constrained outputs enforce syntax, never semantic safety**: Even when a host uses decode-time constrained decoding (token logit masking via JSON Schema/CFG in engines like Outlines or XGrammar) or provider Structured Outputs, valid JSON only guarantees *shape*. An adversarial prompt can still produce schema-valid arguments that request unauthorized mutations or cross-tenant IDs.
- **Deterministic code gates over prompt promises**: Never delegate business limits (`"never delete records without confirmation"`) to the system prompt. Enforce `ConfigDict(extra="forbid")`, `ctx.allow_side_effects`, and `ctx.approved_tools` deterministically in Python before any handler runs.
- **Server-bound identity**: `tenant_id` and `actor_id` must originate strictly from the authenticated `CallerContext`—never from model-generated `raw_args`.
- **When NOT to add complexity**: For single-tenant, read-only internal tools with no external egress, strict Pydantic schemas (`extra="forbid"`), `CallerContext` scoping, and deterministic policy flags eliminate the vast majority of risk without needing dual-LLM orchestration or custom logit-masking infrastructure.

## Behavioral Contract & Invariants (`registry.py`)

### Exceptions, Models & Context Types
- `ToolPolicyError(PermissionError)`: raised on missing/blank `ctx.tenant_id`, identity spoofing (`"tenant_id"` or `"actor_id"` in `raw_args`), read-only mode violations, or missing explicit approval.
- `ToolValidationError(ValueError)`: raised when `raw_args` is not a `dict` or fails Pydantic schema validation.
- `UnknownToolError(LookupError)`: raised when invoking an unregistered tool name.
- `CallerContext(tenant_id: str, actor_id: str, allow_side_effects: bool = False, approved_tools: frozenset[str] = frozenset())`.
- `ToolSpec(name, description, args_model, handler, side_effect=False, requires_approval=False)`.
- `TenantNoteStore`: provided multi-tenant storage keyed by `(tenant_id, note_id)`.

### `StrictToolRegistry` Invariants
- **No permissive schemas (`register(spec: ToolSpec) -> None`)**: MUST verify that `spec.args_model` forbids extra fields (`ConfigDict(extra="forbid")`); otherwise raise `ValueError` (mentioning `extra='forbid'`) without registering the tool.
- **Least-privilege catalog (`list_tools(*, read_only: bool = False) -> list[dict[str, Any]]`)**: returns tool metadata dicts with keys `{"name", "description", "side_effect", "requires_approval", "input_schema"}` (derived from `spec.args_model.model_json_schema()`). When `read_only=True`, any tool with `side_effect=True` MUST be omitted from the returned list.
- **Fail-closed authorization & validation (`invoke(name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any`)**:
  - **Authenticated tenant invariant**: blank `ctx.tenant_id` MUST fail with `ToolPolicyError`.
  - **Lookup & shape invariants**: unknown `name` raises `UnknownToolError`; non-`dict` `raw_args` raises `ToolValidationError`.
  - **Confused-Deputy invariant**: `"tenant_id"` or `"actor_id"` supplied inside `raw_args` MUST fail immediately with `ToolPolicyError` rather than being ignored or passed to the handler.
  - **Schema validation**: `raw_args` MUST be validated against `spec.args_model`, converting `pydantic.ValidationError` into `ToolValidationError`.
  - **Agency & approval gates**: a `side_effect=True` tool when `ctx.allow_side_effects` is `False`, or a `requires_approval=True` tool when `spec.name` is absent from `ctx.approved_tools`, MUST raise `ToolPolicyError` before invoking `spec.handler(validated_args, ctx)`.

### Multi-Tenant Note Tools (`build_notes_registry(store: TenantNoteStore) -> StrictToolRegistry`)
Define strict input models `GetNoteArgs`, `AppendNoteArgs`, and `DeleteNoteArgs` (each with `ConfigDict(extra="forbid")`, `min_length=1` string fields, and **zero** identity fields), and register three tools scoped exclusively to `ctx.tenant_id`:
- `get_note(note_id: str)` (`side_effect=False, requires_approval=False`): reads solely from `ctx.tenant_id` (propagating `KeyError` when missing or owned by another tenant) and returns `{"note_id": note_id, "content": content}`.
- `append_note(note_id: str, content: str)` (`side_effect=True, requires_approval=False`): appends under `ctx.tenant_id` and returns `{"note_id": note_id, "content": updated_content}`.
- `delete_note(note_id: str)` (`side_effect=True, requires_approval=True`): deletes solely under `ctx.tenant_id` (propagating `KeyError` when absent for that tenant) and returns `{"note_id": note_id, "deleted": True}`.

## Recommended FDE Reading

- [MCP Tools Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [How does Constrained Decoding work?](https://outcomeschool.com/blog/constrained-decoding)
