from __future__ import annotations

import json

import pytest
from mcp_runtime import (
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    PROTOCOL_VERSION,
    MCPClient,
    MCPRPCError,
    MCPServer,
)


def _build_server() -> MCPServer:
    server = MCPServer(name="runbook-mcp", version="2.1.0")
    server.register_tool(
        name="add_numbers",
        description="Add two integers",
        input_schema={
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
        },
        handler=lambda args: {"sum": int(args["a"]) + int(args["b"])},
    )
    server.register_tool(
        name="boom",
        description="Always crashes",
        input_schema={"type": "object"},
        handler=lambda _args: (_ for _ in ()).throw(RuntimeError("db offline")),
    )
    server.register_resource(
        uri="mcp://docs/sla.md",
        name="SLA Runbook",
        mime_type="text/markdown",
        reader=lambda: "# SLA\n99.95% uptime target.",
    )
    return server


def test_client_lifecycle_tools_and_resources() -> None:
    server = _build_server()
    client = MCPClient(server.handle_raw)

    with pytest.raises(MCPRPCError) as pre_init:
        client.list_tools()
    assert pre_init.value.code == INVALID_REQUEST

    init_res = client.initialize()
    assert init_res["protocolVersion"] == PROTOCOL_VERSION
    assert init_res["serverInfo"]["name"] == "runbook-mcp"
    assert server.initialized is True

    tools = client.list_tools()
    assert [t["name"] for t in tools] == ["add_numbers", "boom"]

    call_res = client.call_tool("add_numbers", {"a": 4, "b": 9})
    assert call_res["isError"] is False
    assert json.loads(call_res["content"][0]["text"]) == {"sum": 13}

    res = client.read_resource("mcp://docs/sla.md")
    assert res["contents"][0]["mimeType"] == "text/markdown"
    assert "99.95%" in res["contents"][0]["text"]


def test_jsonrpc_standard_error_codes_and_notifications() -> None:
    server = _build_server()

    parse_err = json.loads(server.handle_raw("{not-json") or "")
    assert parse_err["error"]["code"] == PARSE_ERROR
    assert parse_err["id"] is None

    invalid_req = json.loads(server.handle_raw(json.dumps({"id": 7, "method": "initialize"})) or "")
    assert invalid_req["error"]["code"] == INVALID_REQUEST
    assert invalid_req["id"] == 7

    assert server.handle_raw(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})) is None

    client = MCPClient(server.handle_raw)
    client.initialize()

    with pytest.raises(MCPRPCError) as bad_tool:
        client.call_tool("missing_tool", {})
    assert bad_tool.value.code == INVALID_PARAMS

    with pytest.raises(MCPRPCError) as bad_args:
        client.call_tool("add_numbers", {"a": "not-an-int", "b": 2})
    assert bad_args.value.code == INVALID_PARAMS

    with pytest.raises(MCPRPCError) as crash_err:
        client.call_tool("boom", {})
    assert crash_err.value.code == INTERNAL_ERROR

    with pytest.raises(MCPRPCError) as bad_res:
        client.read_resource("mcp://docs/unknown.md")
    assert bad_res.value.code == INVALID_PARAMS

    unknown_method = json.loads(
        server.handle_raw(json.dumps({"jsonrpc": "2.0", "id": 99, "method": "prompts/get"})) or ""
    )
    assert unknown_method["error"]["code"] == METHOD_NOT_FOUND
