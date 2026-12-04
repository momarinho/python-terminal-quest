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
    ToolExecutionError,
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


def test_tools_call_enforces_input_schema_before_handler() -> None:
    server = MCPServer(name="schema-mcp", version="1.0.0")
    calls: list[dict[str, object]] = []

    def _divide_handler(args: dict[str, object]) -> dict[str, float]:
        calls.append(dict(args))
        numerator = float(args["numerator"])  # type: ignore[arg-type]
        denominator = float(args["denominator"])  # type: ignore[arg-type]
        if denominator == 0:
            raise ValueError("denominator cannot be zero")
        return {"quotient": numerator / denominator}

    server.register_tool(
        name="divide",
        description="Divide two numbers",
        input_schema={
            "type": "object",
            "properties": {
                "numerator": {"type": "number"},
                "denominator": {"type": "integer"},
                "label": {"type": "string"},
                "strict": {"type": "boolean"},
                "tags": {"type": "array"},
                "meta": {"type": "object"},
            },
            "required": ["numerator", "denominator"],
        },
        handler=_divide_handler,
    )

    client = MCPClient(server.handle_raw)
    client.initialize()

    # Missing required field must return -32602 without calling the handler
    with pytest.raises(MCPRPCError) as missing_req:
        client.call_tool("divide", {"numerator": 10})
    assert missing_req.value.code == INVALID_PARAMS
    assert calls == []

    # Bool must NOT satisfy JSON Schema "integer" or "number" (even though bool subclasses int)
    with pytest.raises(MCPRPCError) as bool_as_int:
        client.call_tool("divide", {"numerator": 10, "denominator": True})
    assert bool_as_int.value.code == INVALID_PARAMS
    assert calls == []

    with pytest.raises(MCPRPCError) as bool_as_num:
        client.call_tool("divide", {"numerator": False, "denominator": 2})
    assert bool_as_num.value.code == INVALID_PARAMS
    assert calls == []

    # Declared optional property types must also be enforced before handler execution
    for bad_payload in (
        {"numerator": 10, "denominator": 2, "label": 123},
        {"numerator": 10, "denominator": 2, "strict": "yes"},
        {"numerator": 10, "denominator": 2, "tags": "not-a-list"},
        {"numerator": 10, "denominator": 2, "meta": ["not-a-dict"]},
    ):
        with pytest.raises(MCPRPCError) as bad_type:
            client.call_tool("divide", bad_payload)
        assert bad_type.value.code == INVALID_PARAMS
    assert calls == []

    # Valid types reach the handler; domain ValueError still maps to -32602
    with pytest.raises(MCPRPCError) as domain_err:
        client.call_tool("divide", {"numerator": 10, "denominator": 0})
    assert domain_err.value.code == INVALID_PARAMS
    assert len(calls) == 1

    ok = client.call_tool(
        "divide",
        {"numerator": 9.0, "denominator": 3, "label": "ok", "strict": True, "tags": ["a"], "meta": {"k": 1}},
    )
    assert json.loads(ok["content"][0]["text"]) == {"quotient": 3.0}


def test_tools_call_application_is_error_distinct_from_protocol_error() -> None:
    server = MCPServer(name="tickets-mcp", version="1.0.0")

    def _lookup_ticket(args: dict[str, object]) -> dict[str, str]:
        ticket_id = str(args["ticket_id"])
        if ticket_id == "T-404":
            raise ToolExecutionError("Ticket 'T-404' not found in upstream CRM")
        return {"ticket_id": ticket_id, "status": "open"}

    server.register_tool(
        name="lookup_ticket",
        description="Look up a support ticket by ID",
        input_schema={
            "type": "object",
            "properties": {"ticket_id": {"type": "string"}},
            "required": ["ticket_id"],
        },
        handler=_lookup_ticket,
    )

    client = MCPClient(server.handle_raw)
    client.initialize()

    # Application-level failure returns a JSON-RPC result with isError=True (no MCPRPCError)
    app_err = client.call_tool("lookup_ticket", {"ticket_id": "T-404"})
    assert app_err == {
        "content": [{"type": "text", "text": "Ticket 'T-404' not found in upstream CRM"}],
        "isError": True,
    }

    raw_reply = json.loads(
        server.handle_raw(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 42,
                    "method": "tools/call",
                    "params": {"name": "lookup_ticket", "arguments": {"ticket_id": "T-404"}},
                }
            )
        )
        or ""
    )
    assert "error" not in raw_reply
    assert raw_reply["result"]["isError"] is True

    ok = client.call_tool("lookup_ticket", {"ticket_id": "T-100"})
    assert ok["isError"] is False
    assert json.loads(ok["content"][0]["text"]) == {"ticket_id": "T-100", "status": "open"}
