from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ToolPolicyError(PermissionError):
    """Raised when caller context or policy blocks tool execution."""


class ToolValidationError(ValueError):
    """Raised when tool arguments fail strict schema validation."""


class UnknownToolError(LookupError):
    """Raised when an unregistered tool name is invoked."""


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    actor_id: str
    allow_side_effects: bool = False
    approved_tools: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Any, CallerContext], Any]
    side_effect: bool = False
    requires_approval: bool = False


class TenantNoteStore:
    """In-memory multi-tenant note store keyed by (tenant_id, note_id)."""

    def __init__(self) -> None:
        self._notes: dict[tuple[str, str], str] = {}

    def put(self, tenant_id: str, note_id: str, content: str) -> None:
        self._notes[(tenant_id, note_id)] = content

    def get(self, tenant_id: str, note_id: str) -> str:
        if (tenant_id, note_id) not in self._notes:
            raise KeyError(f"Note '{note_id}' not found")
        return self._notes[(tenant_id, note_id)]

    def append(self, tenant_id: str, note_id: str, content: str) -> str:
        existing = self._notes.get((tenant_id, note_id), "")
        updated = f"{existing}\n{content}".strip() if existing else content
        self._notes[(tenant_id, note_id)] = updated
        return updated

    def delete(self, tenant_id: str, note_id: str) -> bool:
        if (tenant_id, note_id) not in self._notes:
            raise KeyError(f"Note '{note_id}' not found")
        del self._notes[(tenant_id, note_id)]
        return True


class GetNoteArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note_id: str = Field(min_length=1)


class AppendNoteArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note_id: str = Field(min_length=1)
    content: str = Field(min_length=1)


class DeleteNoteArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note_id: str = Field(min_length=1)


@dataclass
class StrictToolRegistry:
    """Registry enforcing extra='forbid' schemas, policy modes, and tenant scoping."""

    _tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(self, spec: ToolSpec) -> None:
        if spec.args_model.model_config.get("extra") != "forbid":
            raise ValueError(f"Tool '{spec.name}' args_model must set ConfigDict(extra='forbid')")
        self._tools[spec.name] = spec

    def list_tools(self, *, read_only: bool = False) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        for spec in self._tools.values():
            if read_only and spec.side_effect:
                continue
            tools.append(
                {
                    "name": spec.name,
                    "description": spec.description,
                    "side_effect": spec.side_effect,
                    "requires_approval": spec.requires_approval,
                    "input_schema": spec.args_model.model_json_schema(),
                }
            )
        return tools

    def invoke(self, name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any:
        if not ctx.tenant_id.strip():
            raise ToolPolicyError("Authenticated tenant_id is required")

        spec = self._tools.get(name)
        if spec is None:
            raise UnknownToolError(f"Unknown tool: {name}")

        if not isinstance(raw_args, dict):
            raise ToolValidationError("Tool arguments must be a dictionary")

        if "tenant_id" in raw_args or "actor_id" in raw_args:
            raise ToolPolicyError("Identity fields cannot be supplied in tool arguments")

        try:
            validated = spec.args_model.model_validate(raw_args)
        except ValidationError as exc:
            raise ToolValidationError(str(exc)) from exc

        if spec.side_effect and not ctx.allow_side_effects:
            raise ToolPolicyError(f"Tool '{spec.name}' is disabled in read-only mode")

        if spec.requires_approval and spec.name not in ctx.approved_tools:
            raise ToolPolicyError(f"Tool '{spec.name}' requires explicit approval")

        return spec.handler(validated, ctx)


def build_notes_registry(store: TenantNoteStore) -> StrictToolRegistry:
    registry = StrictToolRegistry()

    def _get_note(args: GetNoteArgs, ctx: CallerContext) -> dict[str, str]:
        return {"note_id": args.note_id, "content": store.get(ctx.tenant_id, args.note_id)}

    def _append_note(args: AppendNoteArgs, ctx: CallerContext) -> dict[str, str]:
        updated = store.append(ctx.tenant_id, args.note_id, args.content)
        return {"note_id": args.note_id, "content": updated}

    def _delete_note(args: DeleteNoteArgs, ctx: CallerContext) -> dict[str, Any]:
        deleted = store.delete(ctx.tenant_id, args.note_id)
        return {"note_id": args.note_id, "deleted": deleted}

    registry.register(
        ToolSpec(
            name="get_note",
            description="Read a note owned by the caller tenant.",
            args_model=GetNoteArgs,
            handler=_get_note,
            side_effect=False,
            requires_approval=False,
        )
    )
    registry.register(
        ToolSpec(
            name="append_note",
            description="Append text to a note owned by the caller tenant.",
            args_model=AppendNoteArgs,
            handler=_append_note,
            side_effect=True,
            requires_approval=False,
        )
    )
    registry.register(
        ToolSpec(
            name="delete_note",
            description="Permanently delete a note owned by the caller tenant.",
            args_model=DeleteNoteArgs,
            handler=_delete_note,
            side_effect=True,
            requires_approval=True,
        )
    )
    return registry
