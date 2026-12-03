from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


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
        """Register a ToolSpec after verifying ``args_model.model_config['extra'] == 'forbid'``."""
        raise NotImplementedError("Implement StrictToolRegistry.register")

    def list_tools(self, *, read_only: bool = False) -> list[dict[str, Any]]:
        """Return tool metadata dicts with keys ``name``, ``description``, ``side_effect``, ``requires_approval``, and ``input_schema``."""
        raise NotImplementedError("Implement StrictToolRegistry.list_tools")

    def invoke(self, name: str, raw_args: dict[str, Any], ctx: CallerContext) -> Any:
        """Enforce tenant context, identity stripping, strict schema validation, and side-effect/approval policies."""
        raise NotImplementedError("Implement StrictToolRegistry.invoke")


def build_notes_registry(store: TenantNoteStore) -> StrictToolRegistry:
    """Build a StrictToolRegistry with tenant-scoped note tools and exact dict return shapes:

    - ``get_note`` (read-only): returns ``{"note_id": note_id, "content": content}``
    - ``append_note`` (``side_effect=True``): returns ``{"note_id": note_id, "content": updated_content}``
    - ``delete_note`` (``side_effect=True, requires_approval=True``): returns ``{"note_id": note_id, "deleted": True}``
    """
    raise NotImplementedError("Implement build_notes_registry")
