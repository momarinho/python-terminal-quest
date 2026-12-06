from __future__ import annotations

import json
from pathlib import Path

import pytest
from mcp_skills_runtime import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    MCPClient,
    MCPRPCError,
    MCPServer,
    SkillLoader,
    SkillNotFoundError,
    SkillPathError,
    ToolExecutionError,
)


def _build_server() -> MCPServer:
    server = MCPServer(name="ops-mcp", version="2.0.0")
    server.register_tool(
        name="echo_ticket",
        description="Return ticket status",
        input_schema={
            "type": "object",
            "required": ["ticket_id"],
            "properties": {"ticket_id": {"type": "string"}},
        },
        handler=lambda args: f"ticket:{args['ticket_id']}",
    )
    server.register_tool(
        name="flaky_tool",
        description="Raises application ToolExecutionError",
        input_schema={"type": "object", "properties": {}},
        handler=lambda args: (_ for _ in ()).throw(ToolExecutionError("upstream timeout")),
    )
    server.register_resource(
        uri="mcp://acme/runbook.md",
        name="Runbook",
        mime_type="text/markdown",
        reader=lambda: "# Escalation Runbook\nPage on-call.",
    )
    return server


def test_mcp_lifecycle_tools_resources_and_error_codes() -> None:
    server = _build_server()
    client = MCPClient(server.handle_raw)

    # Calling before initialize must fail with INVALID_REQUEST
    with pytest.raises(MCPRPCError) as uninit_exc:
        client.list_tools()
    assert uninit_exc.value.code == INVALID_REQUEST

    init_res = client.initialize()
    assert init_res["serverInfo"]["name"] == "ops-mcp"
    assert server.initialized is True

    tools = client.list_tools()
    assert [t["name"] for t in tools] == ["echo_ticket", "flaky_tool"]

    call_res = client.call_tool("echo_ticket", {"ticket_id": "INC-42"})
    assert call_res == {"content": [{"type": "text", "text": "ticket:INC-42"}], "isError": False}

    err_res = client.call_tool("flaky_tool", {})
    assert err_res == {"content": [{"type": "text", "text": "upstream timeout"}], "isError": True}

    res_read = client.read_resource("mcp://acme/runbook.md")
    assert res_read["contents"][0]["text"].startswith("# Escalation Runbook")

    with pytest.raises(MCPRPCError) as bad_args:
        client.call_tool("echo_ticket", {"ticket_id": 123})
    assert bad_args.value.code == INVALID_PARAMS

    parse_err = json.loads(server.handle_raw("{bad-json") or "{}")
    assert parse_err["error"]["code"] == PARSE_ERROR

    unknown_method = json.loads(
        server.handle_raw(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "prompts/get"})) or "{}"
    )
    assert unknown_method["error"]["code"] == METHOD_NOT_FOUND


def test_skill_loader_progressive_disclosure_and_path_confinement(tmp_path: Path) -> None:
    triage_dir = tmp_path / "triage-skill"
    triage_dir.mkdir()
    (triage_dir / "SKILL.md").write_text(
        "---\nname: incident-triage\ndescription: Classify P1/P2 outages.\n---\n\n## Steps\n1. Check logs.\n",
        encoding="utf-8",
    )
    (triage_dir / "checklist.md").write_text("- Verify error budget", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP_SECRET", encoding="utf-8")

    loader = SkillLoader(tmp_path)
    discovered = loader.discover_skills()
    assert len(discovered) == 1
    assert discovered[0].name == "incident-triage"
    assert discovered[0].description == "Classify P1/P2 outages."

    body = loader.load_skill_body("incident-triage")
    assert "## Steps" in body
    assert "name: incident-triage" not in body

    assert loader.load_reference("incident-triage", "checklist.md") == "- Verify error budget"

    with pytest.raises(SkillNotFoundError):
        loader.load_skill_body("missing-skill")

    with pytest.raises(SkillPathError):
        loader.load_reference("incident-triage", "../secret.txt")
