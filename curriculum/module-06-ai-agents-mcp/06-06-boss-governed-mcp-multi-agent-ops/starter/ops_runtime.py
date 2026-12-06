from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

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


def validate_external_url(url: str, dns_resolver: Callable[[str], list[str]]) -> str:
    """Enforce https:// and block private/loopback/link-local/metadata IPs (including IPv4-mapped IPv6)."""
    raise NotImplementedError("Implement validate_external_url")


def read_tenant_file(tenant_root: Path, tenant_id: str, relative_path: str) -> str:
    """Resolve relative_path inside tenant_root/tenant_id; raise SecurityGuardError on escape."""
    raise NotImplementedError("Implement read_tenant_file")


def sanitize_untrusted_text(raw_text: str, *, source: str) -> str:
    """Strip zero-width chars, neutralize <untrusted_data tags, and wrap in <untrusted_data source=...>."""
    raise NotImplementedError("Implement sanitize_untrusted_text")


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
        """Register McpToolSpec; raise ValueError if args_model lacks ConfigDict(extra='forbid')."""
        raise NotImplementedError("Implement HardenedMcpServer.register_tool")

    def register_resource(self, spec: McpResourceSpec) -> None:
        self._resources[spec.uri] = spec

    def handle_request(self, request: dict[str, Any], ctx: CallerContext) -> dict[str, Any] | None:
        """Handle initialize, notifications/initialized, tools/list, tools/call, and resources/read."""
        raise NotImplementedError("Implement HardenedMcpServer.handle_request")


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
        raise NotImplementedError("Implement SqliteOpsCheckpointStore.save")

    def load(self, run_id: str) -> OpsSnapshot:
        raise NotImplementedError("Implement SqliteOpsCheckpointStore.load")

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

    def start(self, run_id: str, goal: str, ctx: CallerContext) -> OpsSnapshot:
        """Start governed runtime until COMPLETED, WAITING_APPROVAL, BUDGET_EXCEEDED, or ESCALATED_PING_PONG."""
        raise NotImplementedError("Implement CustomerOpsRuntime.start")

    def resume(self, run_id: str, ctx: CallerContext, *, approve: bool) -> OpsSnapshot:
        """Idempotently approve or reject pending HITL MCP tool call and continue execution."""
        raise NotImplementedError("Implement CustomerOpsRuntime.resume")
