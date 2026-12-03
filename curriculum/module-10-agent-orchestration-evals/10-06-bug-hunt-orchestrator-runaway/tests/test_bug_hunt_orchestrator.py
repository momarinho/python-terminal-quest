import json
from decimal import Decimal
from typing import Any

from orchestrator import (
    AgentOrchestrator,
    BudgetTracker,
    LlmResponse,
    WorkerHandoffDTO,
)


class ScriptedLlm:
    def __init__(self, responses: list[LlmResponse], *, safety_cap: int = 12) -> None:
        self._responses = list(responses)
        self._safety_cap = safety_cap
        self.calls = 0

    def complete(self, prompt: str) -> LlmResponse:
        self.calls += 1
        if self.calls > self._safety_cap:
            raise AssertionError("Runaway infinite loop detected by test safety cap")
        idx = min(self.calls - 1, len(self._responses) - 1)
        return self._responses[idx]


class RecordingTools:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, tool_name: str, args: dict[str, Any]) -> str:
        self.calls.append((tool_name, args))
        return "RAW_BLOB:" + ("Z" * 400)


class RecordingWorker:
    def __init__(self) -> None:
        self.received: list[WorkerHandoffDTO] = []

    def run_task(self, handoff: WorkerHandoffDTO) -> str:
        self.received.append(handoff)
        return "worker ok"


def test_duplicate_tool_call_loop_halts_before_runaway() -> None:
    loop_resp = LlmResponse(
        content=json.dumps({"action": "TOOL", "tool_name": "fetch_metrics", "args": {"service": "checkout"}}),
        tokens_used=40,
        cost_usd=Decimal("0.0010"),
    )
    llm = ScriptedLlm([loop_resp], safety_cap=10)
    tools = RecordingTools()
    orch = AgentOrchestrator(
        llm=llm,
        tools=tools,
        workers={},
        budget=BudgetTracker(max_tokens=5000, max_usd=Decimal("1.00")),
        max_steps=15,
        max_duplicate_tool_calls=2,
    )

    result = orch.run("Check checkout latency")
    assert result.status == "HALTED_LOOP"
    assert len(tools.calls) == 2


def test_handoff_isolates_context_and_prevents_transcript_bloat() -> None:
    responses = [
        LlmResponse(
            content=json.dumps({"action": "TOOL", "tool_name": f"tool_{i}", "args": {"i": i}}),
            tokens_used=20,
            cost_usd=Decimal("0.0005"),
        )
        for i in range(5)
    ]
    responses.append(
        LlmResponse(
            content=json.dumps({"action": "DELEGATE", "worker": "diag", "goal": "Summarize"}),
            tokens_used=20,
            cost_usd=Decimal("0.0005"),
        )
    )
    responses.append(
        LlmResponse(
            content=json.dumps({"action": "FINISH", "answer": "Done"}),
            tokens_used=20,
            cost_usd=Decimal("0.0005"),
        )
    )
    worker = RecordingWorker()
    orch = AgentOrchestrator(
        llm=ScriptedLlm(responses),
        tools=RecordingTools(),
        workers={"diag": worker},
        budget=BudgetTracker(max_tokens=5000, max_usd=Decimal("1.00")),
        max_handoff_items=3,
    )

    result = orch.run("Inspect logs")
    assert result.status == "COMPLETED"
    handoff = worker.received[0]
    assert len(handoff.context_items) <= 3
    assert all(len(item) <= 160 for item in handoff.context_items)
    assert all("RAW_BLOB:" not in item for item in handoff.context_items)


def test_failed_llm_retries_charge_budget_and_halt_before_overspend() -> None:
    bad_json = LlmResponse(content="not-json", tokens_used=150, cost_usd=Decimal("0.0060"))
    valid_finish = LlmResponse(
        content=json.dumps({"action": "FINISH", "answer": "Recovered"}),
        tokens_used=150,
        cost_usd=Decimal("0.0060"),
    )
    budget = BudgetTracker(max_tokens=1000, max_usd=Decimal("0.0150"))
    orch = AgentOrchestrator(
        llm=ScriptedLlm([bad_json, bad_json, valid_finish]),
        tools=RecordingTools(),
        workers={},
        budget=budget,
        max_retries=2,
    )

    # 2 failed retries (0.0120) + 3rd call (0.0060) would hit 0.0180 > 0.0150
    result = orch.run("Triage alert")
    assert result.status == "HALTED_BUDGET"
    assert budget.usd_spent == Decimal("0.0120")
    assert budget.usd_spent <= budget.max_usd
