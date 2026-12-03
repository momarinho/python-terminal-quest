from __future__ import annotations

import pytest
from pydantic import BaseModel
from registry import (
    CallerContext,
    StrictToolRegistry,
    TenantNoteStore,
    ToolPolicyError,
    ToolSpec,
    ToolValidationError,
    UnknownToolError,
    build_notes_registry,
)


def test_registry_rejects_permissive_schema_and_filters_readonly() -> None:
    class LooseArgs(BaseModel):
        query: str

    reg = StrictToolRegistry()
    with pytest.raises(ValueError, match="extra='forbid'"):
        reg.register(
            ToolSpec(
                name="loose",
                description="Unsafe",
                args_model=LooseArgs,
                handler=lambda args, _ctx: args.query,
            )
        )

    store = TenantNoteStore()
    notes_reg = build_notes_registry(store)
    readonly_names = [t["name"] for t in notes_reg.list_tools(read_only=True)]
    all_names = [t["name"] for t in notes_reg.list_tools(read_only=False)]
    assert readonly_names == ["get_note"]
    assert all_names == ["get_note", "append_note", "delete_note"]


def test_extra_forbid_and_confused_deputy_protection() -> None:
    store = TenantNoteStore()
    store.put("tenant-a", "runbook-1", "Restart worker pool")
    store.put("tenant-b", "secret-9", "Tenant B M&A plan")
    reg = build_notes_registry(store)

    ctx_a = CallerContext(tenant_id="tenant-a", actor_id="user-1", allow_side_effects=False)
    assert reg.invoke("get_note", {"note_id": "runbook-1"}, ctx_a)["content"] == "Restart worker pool"

    with pytest.raises(ToolPolicyError):
        reg.invoke("get_note", {"note_id": "secret-9", "tenant_id": "tenant-b"}, ctx_a)

    with pytest.raises(ToolValidationError):
        reg.invoke("get_note", {"note_id": "runbook-1", "unexpected": "x"}, ctx_a)

    with pytest.raises(KeyError):
        reg.invoke("get_note", {"note_id": "secret-9"}, ctx_a)

    with pytest.raises(UnknownToolError):
        reg.invoke("drop_all", {}, ctx_a)


def test_side_effect_and_approval_policies() -> None:
    store = TenantNoteStore()
    store.put("tenant-a", "n-1", "Initial")
    reg = build_notes_registry(store)

    readonly_ctx = CallerContext(tenant_id="tenant-a", actor_id="u-1", allow_side_effects=False)
    with pytest.raises(ToolPolicyError):
        reg.invoke("append_note", {"note_id": "n-1", "content": "More"}, readonly_ctx)

    write_no_approval = CallerContext(tenant_id="tenant-a", actor_id="u-1", allow_side_effects=True)
    res = reg.invoke("append_note", {"note_id": "n-1", "content": "More"}, write_no_approval)
    assert res["content"] == "Initial\nMore"

    with pytest.raises(ToolPolicyError):
        reg.invoke("delete_note", {"note_id": "n-1"}, write_no_approval)

    approved_ctx = CallerContext(
        tenant_id="tenant-a",
        actor_id="u-1",
        allow_side_effects=True,
        approved_tools=frozenset({"delete_note"}),
    )
    assert reg.invoke("delete_note", {"note_id": "n-1"}, approved_ctx) == {
        "note_id": "n-1",
        "deleted": True,
    }
