from __future__ import annotations

import ipaddress
import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
PROTOCOL_VERSION = "2024-11-05"

AuditOutcome = Literal["ALLOWED", "BLOCKED", "ERROR"]
RuntimeStatus = Literal[
    "RUNNING",
    "WAITING_APPROVAL",
    "COMPLETED",
    "REJECTED",
    "BUDGET_EXCEEDED",
    "ESCALATED_PING_PONG",
]

_ZERO_WIDTH_CHARS = ("\u200b", "\u200c", "\u200d", "\ufeff")


class SecurityGuardError(PermissionError):
    """Raised when SSRF, path confinement, or policy checks block an operation."""


class CheckpointNotFoundError(KeyError):
    """Raised when no checkpoint exists for run_id."""


class InvalidResumeStateError(RuntimeError):
    """Raised when resume() is called from an incompatible state."""


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    actor_id: str
    allow_side_effects: bool = False
    approved_tools: frozenset[str] = frozenset()


@dataclass(frozen=True)
class AuditEvent:
    tenant_id: str
    actor_id: str
    method: str
    target: str
    outcome: AuditOutcome
    detail: str = ""


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Any, CallerContext], Any]
    side_effect: bool = False
    requires_approval: bool = False


@dataclass(frozen=True)
class McpResourceSpec:
    uri: str
    name: str
    mime_type: str
    reader: Callable[[CallerContext], str]


def _is_blocked_ip(ip_str: str) -> bool:
    addr = ipaddress.ip_address(ip_str)
    effective = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    return (
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_multicast
        or effective.is_unspecified
    )


def validate_external_url(url: str, dns_resolver: Callable[[str], list[str]]) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SecurityGuardError(f"Blocked non-HTTPS or malformed URL: {url}")
    resolved = dns_resolver(parsed.hostname)
    if not resolved:
        raise SecurityGuardError(f"DNS resolution returned no IPs for {parsed.hostname}")
    for raw_ip in resolved:
        try:
            blocked = _is_blocked_ip(raw_ip)
        except ValueError as exc:
            raise SecurityGuardError(f"Invalid resolved IP '{raw_ip}'") from exc
        if blocked:
            raise SecurityGuardError(f"Blocked SSRF target IP: {raw_ip}")
    return url


def read_tenant_file(tenant_root: Path, tenant_id: str, relative_path: str) -> str:
    base = (Path(tenant_root) / tenant_id).resolve()
    target = (base / relative_path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise SecurityGuardError(f"Path escape or missing file blocked: {relative_path}")
    return target.read_text(encoding="utf-8")


def sanitize_untrusted_text(raw_text: str, *, source: str) -> str:
    cleaned = raw_text
    for ch in _ZERO_WIDTH_CHARS:
        cleaned = cleaned.replace(ch, "")
    cleaned = cleaned.replace("<untrusted_data", "&lt;untrusted_data")
    cleaned = cleaned.replace("</untrusted_data", "&lt;/untrusted_data")
    return f'<untrusted_data source="{source}">\n{cleaned}\n</untrusted_data>'


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _success_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


class HardenedMcpServer:
    """Offline JSON-RPC 2.0 MCP server with strict schemas, tenant binding, and audit log."""

    def __init__(self, name: str = "ops-mcp", version: str = "1.0.0") -> None:
        self.name = name
        self.version = version
        self._initialized = False
        self._tools: dict[str, McpToolSpec] = {}
        self._resources: dict[str, McpResourceSpec] = {}
        self.audit_log: list[AuditEvent] = []

    def register_tool(self, spec: McpToolSpec) -> None:
        if spec.args_model.model_config.get("extra") != "forbid":
            raise ValueError(f"Tool '{spec.name}' args_model must set ConfigDict(extra='forbid')")
        self._tools[spec.name] = spec

    def register_resource(self, spec: McpResourceSpec) -> None:
        self._resources[spec.uri] = spec

    def _audit(self, ctx: CallerContext, method: str, target: str, outcome: AuditOutcome, detail: str = "") -> None:
        self.audit_log.append(
            AuditEvent(
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                method=method,
                target=target,
                outcome=outcome,
                detail=detail,
            )
        )

    def handle_request(self, request: dict[str, Any], ctx: CallerContext) -> dict[str, Any] | None:
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            return _error_response(request.get("id") if isinstance(request, dict) else None, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")

        has_id = "id" in request
        req_id = request.get("id")
        method = request.get("method")
        if not isinstance(method, str) or not method.strip():
            return _error_response(req_id if has_id else None, INVALID_REQUEST, "Invalid method")

        params = request.get("params") or {}
        if not isinstance(params, dict):
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "params must be an object")

        if method == "notifications/initialized":
            return None if not has_id else _success_response(req_id, {})

        if method == "initialize":
            self._initialized = True
            return None if not has_id else _success_response(
                req_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": self.name, "version": self.version},
                },
            )

        if method in {"tools/list", "tools/call", "resources/read"} and not self._initialized:
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, "Server not initialized")

        if method == "tools/list":
            tools = [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "inputSchema": spec.args_model.model_json_schema(),
                }
                for spec in self._tools.values()
                if ctx.allow_side_effects or not spec.side_effect
            ]
            return None if not has_id else _success_response(req_id, {"tools": tools})

        if method == "tools/call":
            return self._handle_tool_call(req_id, has_id, params, ctx)

        if method == "resources/read":
            return self._handle_resource_read(req_id, has_id, params, ctx)

        return None if not has_id else _error_response(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")

    def _handle_tool_call(
        self,
        req_id: Any,
        has_id: bool,
        params: dict[str, Any],
        ctx: CallerContext,
    ) -> dict[str, Any] | None:
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})
        if not isinstance(tool_name, str) or not tool_name.strip() or not isinstance(arguments, dict):
            self._audit(ctx, "tools/call", str(tool_name), "ERROR", "Invalid tools/call params")
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "Invalid tools/call parameters")

        if not ctx.tenant_id.strip():
            self._audit(ctx, "tools/call", tool_name, "BLOCKED", "Missing tenant_id")
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, "Authenticated tenant_id required")

        if "tenant_id" in arguments or "actor_id" in arguments:
            self._audit(ctx, "tools/call", tool_name, "BLOCKED", "Confused Deputy identity override")
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, "Identity fields cannot be supplied in arguments")

        spec = self._tools.get(tool_name)
        if spec is None:
            self._audit(ctx, "tools/call", tool_name, "ERROR", "Unknown tool")
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, f"Unknown tool: {tool_name}")

        try:
            validated = spec.args_model.model_validate(arguments)
        except ValidationError as exc:
            self._audit(ctx, "tools/call", tool_name, "ERROR", "Schema validation failed")
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, str(exc))

        if spec.side_effect and not ctx.allow_side_effects:
            self._audit(ctx, "tools/call", tool_name, "BLOCKED", "Side effects disabled")
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, f"Tool '{tool_name}' disabled in read-only mode")

        if spec.requires_approval and tool_name not in ctx.approved_tools:
            self._audit(ctx, "tools/call", tool_name, "BLOCKED", "Approval required")
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, f"Tool '{tool_name}' requires explicit approval")

        try:
            output = spec.handler(validated, ctx)
        except SecurityGuardError as exc:
            self._audit(ctx, "tools/call", tool_name, "BLOCKED", str(exc))
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, str(exc))
        except Exception as exc:
            self._audit(ctx, "tools/call", tool_name, "ERROR", str(exc))
            return None if not has_id else _error_response(req_id, INTERNAL_ERROR, str(exc))

        text = output if isinstance(output, str) else json.dumps(output)
        self._audit(ctx, "tools/call", tool_name, "ALLOWED")
        return None if not has_id else _success_response(req_id, {"content": [{"type": "text", "text": text}], "isError": False})

    def _handle_resource_read(
        self,
        req_id: Any,
        has_id: bool,
        params: dict[str, Any],
        ctx: CallerContext,
    ) -> dict[str, Any] | None:
        uri = params.get("uri", "")
        if not isinstance(uri, str) or not uri.strip():
            self._audit(ctx, "resources/read", str(uri), "ERROR", "Invalid URI")
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, "Invalid resources/read uri")

        spec = self._resources.get(uri)
        if spec is None:
            self._audit(ctx, "resources/read", uri, "ERROR", "Unknown resource")
            return None if not has_id else _error_response(req_id, INVALID_PARAMS, f"Unknown resource: {uri}")

        try:
            text = spec.reader(ctx)
        except SecurityGuardError as exc:
            self._audit(ctx, "resources/read", uri, "BLOCKED", str(exc))
            return None if not has_id else _error_response(req_id, INVALID_REQUEST, str(exc))
        except Exception as exc:
            self._audit(ctx, "resources/read", uri, "ERROR", str(exc))
            return None if not has_id else _error_response(req_id, INTERNAL_ERROR, str(exc))

        self._audit(ctx, "resources/read", uri, "ALLOWED")
        return None if not has_id else _success_response(req_id, {"contents": [{"uri": uri, "mimeType": spec.mime_type, "text": text}]})


class OpsBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(ge=1)
    max_tokens: int = Field(ge=1)
    max_usd: Decimal = Field(gt=Decimal("0"))


class WorkerHandoffDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task_id: str
    tenant_id: str
    goal: str = Field(min_length=3)
    scoped_facts: tuple[str, ...] = ()
    allowed_tools: tuple[str, ...] = ()


class WorkerResultDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    worker_name: str
    summary: str
    tokens_used: int = Field(ge=0, default=0)
    cost_usd: Decimal = Field(ge=Decimal("0"), default=Decimal("0"))


@dataclass(frozen=True)
class PlannerDecision:
    action: Literal["DELEGATE", "HITL_TOOL", "FINISH"]
    target_worker: str = ""
    task_goal: str = ""
    scoped_facts: tuple[str, ...] = ()
    tool_name: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)
    final_answer: str = ""
    tokens_used: int = 0
    cost_usd: Decimal = Decimal("0")


class SupervisorPort(Protocol):
    def decide(
        self,
        goal: str,
        summaries: tuple[str, ...],
        step: int,
    ) -> PlannerDecision: ...


class WorkerPort(Protocol):
    def execute(self, task: WorkerHandoffDTO, mcp: HardenedMcpServer, ctx: CallerContext) -> WorkerResultDTO: ...


@dataclass(frozen=True)
class WorkerSpec:
    name: str
    allowed_tools: tuple[str, ...]
    handler: WorkerPort


class PendingMcpAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class OpsSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    tenant_id: str
    goal: str
    status: RuntimeStatus
    steps_used: int = 0
    tokens_used: int = 0
    usd_spent: Decimal = Decimal("0")
    summaries: list[str] = Field(default_factory=list)
    executed_action_ids: list[str] = Field(default_factory=list)
    pending_action: PendingMcpAction | None = None
    final_answer: str = ""


class SqliteOpsCheckpointStore:
    """SQLite persistence layer for CustomerOpsRuntime checkpoints."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ops_checkpoints (
                run_id TEXT PRIMARY KEY,
                snapshot_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def save(self, snapshot: OpsSnapshot) -> None:
        now = datetime.now(UTC).isoformat()
        self._conn.execute(
            """
            INSERT INTO ops_checkpoints (run_id, snapshot_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                snapshot_json = excluded.snapshot_json,
                updated_at = excluded.updated_at
            """,
            (snapshot.run_id, snapshot.model_dump_json(), now),
        )
        self._conn.commit()

    def load(self, run_id: str) -> OpsSnapshot:
        row = self._conn.execute(
            "SELECT snapshot_json FROM ops_checkpoints WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise CheckpointNotFoundError(f"Unknown checkpoint run_id: {run_id}")
        return OpsSnapshot.model_validate_json(row[0])

    def close(self) -> None:
        self._conn.close()


class CustomerOpsRuntime:
    """Governed multi-agent + MCP runtime with budgets, ping-pong detection, and SQLite HITL."""

    def __init__(
        self,
        *,
        mcp: HardenedMcpServer,
        supervisor: SupervisorPort,
        workers: dict[str, WorkerSpec],
        store: SqliteOpsCheckpointStore,
        budget: OpsBudget,
        max_ping_pong: int = 2,
    ) -> None:
        self.mcp = mcp
        self.supervisor = supervisor
        self.workers = dict(workers)
        self.store = store
        self.budget = budget
        self.max_ping_pong = max_ping_pong

    def _can_afford(self, snapshot: OpsSnapshot, steps: int, tokens: int, cost: Decimal) -> bool:
        return (
            snapshot.steps_used + steps <= self.budget.max_steps
            and snapshot.tokens_used + tokens <= self.budget.max_tokens
            and snapshot.usd_spent + cost <= self.budget.max_usd
        )

    def _run_loop(self, snapshot: OpsSnapshot, ctx: CallerContext) -> OpsSnapshot:
        edge_counts: Counter[tuple[str, str]] = Counter()
        prev_worker: str | None = None
        last_signature: tuple[str, str] | None = None
        consecutive_repeats = 0

        while True:
            next_step = snapshot.steps_used + 1
            decision = self.supervisor.decide(snapshot.goal, tuple(snapshot.summaries), next_step)

            if not self._can_afford(snapshot, 1, decision.tokens_used, decision.cost_usd):
                snapshot.status = "BUDGET_EXCEEDED"
                self.store.save(snapshot)
                return snapshot

            snapshot.steps_used += 1
            snapshot.tokens_used += decision.tokens_used
            snapshot.usd_spent += decision.cost_usd

            if decision.action == "FINISH":
                snapshot.status = "COMPLETED"
                snapshot.final_answer = decision.final_answer
                self.store.save(snapshot)
                return snapshot

            if decision.action == "HITL_TOOL":
                action_id = f"{snapshot.run_id}:step-{snapshot.steps_used}:{decision.tool_name}"
                snapshot.status = "WAITING_APPROVAL"
                snapshot.pending_action = PendingMcpAction(
                    action_id=action_id,
                    tool_name=decision.tool_name,
                    arguments=dict(decision.tool_args),
                )
                self.store.save(snapshot)
                return snapshot

            spec = self.workers[decision.target_worker]
            sig = (decision.target_worker, decision.task_goal.strip().lower())
            consecutive_repeats = consecutive_repeats + 1 if sig == last_signature else 1
            last_signature = sig
            if consecutive_repeats >= self.max_ping_pong:
                snapshot.status = "ESCALATED_PING_PONG"
                self.store.save(snapshot)
                return snapshot

            if prev_worker is not None and prev_worker != decision.target_worker:
                edge = (prev_worker, decision.target_worker)
                rev = (decision.target_worker, prev_worker)
                edge_counts[edge] += 1
                if edge_counts[rev] >= 1 and edge_counts[edge] >= self.max_ping_pong:
                    snapshot.status = "ESCALATED_PING_PONG"
                    self.store.save(snapshot)
                    return snapshot

            dto = WorkerHandoffDTO(
                task_id=f"{snapshot.run_id}-step-{snapshot.steps_used}",
                tenant_id=snapshot.tenant_id,
                goal=decision.task_goal,
                scoped_facts=tuple(f[:200] for f in decision.scoped_facts[:4]),
                allowed_tools=spec.allowed_tools,
            )
            result = spec.handler.execute(dto, self.mcp, ctx)
            if not self._can_afford(snapshot, 0, result.tokens_used, result.cost_usd):
                snapshot.status = "BUDGET_EXCEEDED"
                self.store.save(snapshot)
                return snapshot

            snapshot.tokens_used += result.tokens_used
            snapshot.usd_spent += result.cost_usd
            snapshot.summaries.append(f"{spec.name}: {result.summary}")
            prev_worker = decision.target_worker
            self.store.save(snapshot)

    def start(self, run_id: str, goal: str, ctx: CallerContext) -> OpsSnapshot:
        snapshot = OpsSnapshot(
            run_id=run_id,
            tenant_id=ctx.tenant_id,
            goal=goal,
            status="RUNNING",
        )
        self.store.save(snapshot)
        return self._run_loop(snapshot, ctx)

    def resume(self, run_id: str, ctx: CallerContext, *, approve: bool) -> OpsSnapshot:
        snapshot = self.store.load(run_id)
        if snapshot.status == "COMPLETED" and approve:
            return snapshot
        if snapshot.status == "REJECTED" and not approve:
            return snapshot
        if snapshot.status != "WAITING_APPROVAL" or snapshot.pending_action is None:
            raise InvalidResumeStateError(f"Cannot resume run '{run_id}' from status={snapshot.status}")

        if not approve:
            snapshot.status = "REJECTED"
            snapshot.pending_action = None
            self.store.save(snapshot)
            return snapshot

        pending = snapshot.pending_action
        if pending.action_id not in snapshot.executed_action_ids:
            approved_ctx = CallerContext(
                tenant_id=ctx.tenant_id,
                actor_id=ctx.actor_id,
                allow_side_effects=True,
                approved_tools=ctx.approved_tools | frozenset({pending.tool_name}),
            )
            reply = self.mcp.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 999,
                    "method": "tools/call",
                    "params": {"name": pending.tool_name, "arguments": pending.arguments},
                },
                approved_ctx,
            )
            if reply is None or "error" in reply:
                raise RuntimeError(f"Approved MCP tool call failed: {reply}")
            text = reply["result"]["content"][0]["text"]
            snapshot.executed_action_ids.append(pending.action_id)
            snapshot.summaries.append(f"{pending.tool_name}: {text}")

        snapshot.pending_action = None
        snapshot.status = "RUNNING"
        self.store.save(snapshot)
        return self._run_loop(snapshot, ctx)
