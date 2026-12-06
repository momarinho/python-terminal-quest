from __future__ import annotations

import json
from decimal import Decimal

import pytest
from agent_loop import (
    AgentLoopRunner,
    AgentMemory,
    CallerContext,
    ConstrainedDecodeError,
    ConstrainedOutputValidator,
    GlobalBudget,
    PlanStep,
    StrictToolRegistry,
    ToolPolicyError,
    ToolSpec,
    ToolValidationError,
)
from pydantic import BaseModel, ConfigDict, Field


class LookupArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(min_length=1)


class RefundArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(min_length=1)
    amount: Decimal = Field(gt=Decimal("0"))


class FetchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1)


def _build_registry() -> StrictToolRegistry:
    reg = StrictToolRegistry()
    reg.register(
        ToolSpec(
            name="lookup_ticket",
            description="Read ticket summary",
            args_model=LookupArgs,
            handler=lambda args, ctx: f"{ctx.tenant_id}:{args.ticket_id}=OPEN",
        )
    )
    reg.register(
        ToolSpec(
            name="issue_refund",
            description="Issue customer refund",
            args_model=RefundArgs,
            handler=lambda args, ctx: f"refunded:{ctx.tenant_id}:{args.ticket_id}:{args.amount}",
            side_effect=True,
            requires_approval=True,
        )
    )
    return reg


def test_constrained_validator_enforces_schema_and_semantic_blocks() -> None:
    valid = ConstrainedOutputValidator.validate_json(
        '{"url": "https://docs.example.com/kb"}',
        FetchArgs,
        blocked_patterns=("169.254.169.254", "<script>"),
    )
    assert valid.url == "https://docs.example.com/kb"

    with pytest.raises(ConstrainedDecodeError):
        ConstrainedOutputValidator.validate_json(
            '{"url": "https://docs.example.com", "extra": 1}',
            FetchArgs,
        )

    with pytest.raises(ConstrainedDecodeError):
        ConstrainedOutputValidator.validate_json(
            '{"url": "http://169.254.169.254/latest/meta-data"}',
            FetchArgs,
            blocked_patterns=("169.254.169.254",),
        )


def test_strict_registry_blocks_confused_deputy_and_unapproved_side_effects() -> None:
    reg = _build_registry()
    read_ctx = CallerContext(tenant_id="acme", actor_id="agent-1", allow_side_effects=False)

    assert [t["name"] for t in reg.list_tools(read_only=True)] == ["lookup_ticket"]

    with pytest.raises(ToolPolicyError):
        reg.invoke("lookup_ticket", {"ticket_id": "T-1", "tenant_id": "other"}, read_ctx)

    with pytest.raises(ToolValidationError):
        reg.invoke("lookup_ticket", {"ticket_id": "T-1", "unknown": True}, read_ctx)

    with pytest.raises(ToolPolicyError):
        reg.invoke("issue_refund", {"ticket_id": "T-1", "amount": "10.00"}, read_ctx)

    approved_ctx = CallerContext(
        tenant_id="acme",
        actor_id="agent-1",
        allow_side_effects=True,
        approved_tools=frozenset({"issue_refund"}),
    )
    assert reg.invoke("issue_refund", {"ticket_id": "T-1", "amount": "10.00"}, approved_ctx) == "refunded:acme:T-1:10.00"


def test_agent_memory_trims_compacts_and_isolates_tenants() -> None:
    mem = AgentMemory(max_entries=2, max_obs_chars=10)
    mem.record_observation(1, "lookup", "123456789012345")
    mem.record_observation(2, "lookup", "ok-2")
    mem.record_observation(3, "lookup", "ok-3")

    assert len(mem.observations) == 2
    assert "1234567890...[truncated]" in mem.compacted_summary
    mem.remember_fact("acme", "tier", "enterprise")
    assert mem.recall_facts("acme") == {"tier": "enterprise"}
    assert mem.recall_facts("globex") == {}


def test_react_loop_completes_and_detects_repeating_loop() -> None:
    reg = _build_registry()
    ctx = CallerContext(tenant_id="acme", actor_id="agent-1")
    budget = GlobalBudget(max_steps=5, max_tokens=1000, max_usd=Decimal("0.50"))

    class HappyReactModel:
        def next_decision(self, goal: str, memory: AgentMemory, step: int) -> str:
            if step == 1:
                return json.dumps(
                    {
                        "done": False,
                        "tool_name": "lookup_ticket",
                        "arguments": {"ticket_id": "T-9"},
                        "tokens_used": 100,
                        "cost_usd": "0.05",
                    }
                )
            return json.dumps(
                {
                    "done": True,
                    "final_answer": memory.observations[-1].text,
                    "tokens_used": 50,
                    "cost_usd": "0.02",
                }
            )

    runner = AgentLoopRunner(reg, budget)
    res = runner.run_react("Check T-9", HappyReactModel(), ctx)
    assert res.status == "COMPLETED"
    assert res.final_answer == "acme:T-9=OPEN"
    assert res.usd_spent == Decimal("0.07")

    class StuckReactModel:
        def next_decision(self, goal: str, memory: AgentMemory, step: int) -> str:
            return json.dumps(
                {
                    "done": False,
                    "tool_name": "lookup_ticket",
                    "arguments": {"ticket_id": "T-9"},
                    "tokens_used": 10,
                    "cost_usd": "0.01",
                }
            )

    stuck_res = AgentLoopRunner(reg, budget).run_react("Stuck", StuckReactModel(), ctx)
    assert stuck_res.status == "HALTED"
    assert stuck_res.halt_reason == "REPEATING_LOOP"


def test_plan_and_execute_replans_and_halts_on_unchanged_plan() -> None:
    reg = _build_registry()
    ctx = CallerContext(tenant_id="acme", actor_id="agent-1", allow_side_effects=False)
    budget = GlobalBudget(max_steps=6, max_tokens=1000, max_usd=Decimal("1.00"))

    class RecoveringPlanner:
        def create_plan(self, goal: str) -> str:
            return json.dumps(
                {
                    "steps": [{"tool_name": "issue_refund", "arguments": {"ticket_id": "T-1", "amount": "5.00"}}],
                    "tokens_used": 80,
                    "cost_usd": "0.04",
                }
            )

        def replan(self, goal: str, failed_step: PlanStep, error: str) -> str:
            return json.dumps(
                {
                    "steps": [{"tool_name": "lookup_ticket", "arguments": {"ticket_id": "T-1"}}],
                    "tokens_used": 40,
                    "cost_usd": "0.02",
                }
            )

    res = AgentLoopRunner(reg, budget).run_plan_execute("Handle T-1", RecoveringPlanner(), ctx, max_replans=1)
    assert res.status == "COMPLETED"
    assert res.replans_used == 1
    assert res.final_answer == "acme:T-1=OPEN"

    class UnchangedPlanner:
        def create_plan(self, goal: str) -> str:
            return json.dumps(
                {"steps": [{"tool_name": "issue_refund", "arguments": {"ticket_id": "T-1", "amount": "5.00"}}]}
            )

        def replan(self, goal: str, failed_step: PlanStep, error: str) -> str:
            return self.create_plan(goal)

    halted = AgentLoopRunner(reg, budget).run_plan_execute("Fail", UnchangedPlanner(), ctx, max_replans=2)
    assert halted.status == "HALTED"
    assert halted.halt_reason == "REPLAN_EXHAUSTED"
