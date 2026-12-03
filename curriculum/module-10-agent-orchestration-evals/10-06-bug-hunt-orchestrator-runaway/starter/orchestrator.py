from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol


class BudgetExceededError(RuntimeError):
    """Raised when charging tokens or USD would exceed configured ceilings."""


@dataclass(frozen=True)
class LlmResponse:
    content: str
    tokens_used: int
    cost_usd: Decimal


class LlmPort(Protocol):
    def complete(self, prompt: str) -> LlmResponse: ...


class ToolPort(Protocol):
    def call(self, tool_name: str, args: dict[str, Any]) -> str: ...


class WorkerPort(Protocol):
    def run_task(self, handoff: WorkerHandoffDTO) -> str: ...


@dataclass(frozen=True)
class WorkerHandoffDTO:
    worker_name: str
    goal: str
    context_items: tuple[str, ...]


@dataclass
class BudgetTracker:
    max_tokens: int
    max_usd: Decimal
    tokens_used: int = 0
    usd_spent: Decimal = field(default_factory=lambda: Decimal("0"))

    def charge(self, tokens: int, cost_usd: Decimal) -> None:
        cost = Decimal(str(cost_usd)) if not isinstance(cost_usd, Decimal) else cost_usd
        if self.tokens_used + tokens > self.max_tokens:
            raise BudgetExceededError("Token budget exceeded")
        if self.usd_spent + cost > self.max_usd:
            raise BudgetExceededError("USD budget exceeded")
        self.tokens_used += tokens
        self.usd_spent += cost


RunStatus = Literal[
    "COMPLETED",
    "HALTED_LOOP",
    "HALTED_BUDGET",
    "HALTED_STEP_LIMIT",
]


@dataclass(frozen=True)
class OrchestratorResult:
    status: RunStatus
    final_answer: str
    steps_taken: int
    tokens_used: int
    usd_spent: Decimal
    handoffs: tuple[WorkerHandoffDTO, ...]


class AgentOrchestrator:
    """Supervisor orchestrator coordinating LLM turns, tools, and workers."""

    def __init__(
        self,
        llm: LlmPort,
        tools: ToolPort,
        workers: dict[str, WorkerPort],
        budget: BudgetTracker,
        *,
        max_steps: int = 10,
        max_retries: int = 2,
        max_duplicate_tool_calls: int = 2,
        max_handoff_items: int = 3,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.workers = dict(workers)
        self.budget = budget
        self.max_steps = max_steps
        self.max_retries = max_retries
        self.max_duplicate_tool_calls = max_duplicate_tool_calls
        self.max_handoff_items = max_handoff_items

    def _call_llm_with_retry(self, prompt: str) -> dict[str, Any]:
        last_error: Exception | None = None
        for _ in range(1 + self.max_retries):
            response = self.llm.complete(prompt)
            try:
                parsed = json.loads(response.content)
                if not isinstance(parsed, dict) or "action" not in parsed:
                    raise ValueError("Response JSON must be an object with 'action'")
                self.budget.charge(response.tokens_used, response.cost_usd)
                return parsed
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
        raise ValueError(f"LLM failed to produce valid JSON action: {last_error}")

    def build_handoff(
        self,
        worker_name: str,
        goal: str,
        transcript: list[str],
        tool_outputs: list[str],
    ) -> WorkerHandoffDTO:
        combined = [*transcript, *tool_outputs]
        return WorkerHandoffDTO(
            worker_name=worker_name,
            goal=goal,
            context_items=tuple(combined),
        )

    def run(self, goal: str) -> OrchestratorResult:
        transcript: list[str] = [f"goal:{goal}"]
        tool_outputs: list[str] = []
        handoffs: list[WorkerHandoffDTO] = []
        steps = 0

        while True:
            steps += 1
            prompt = "\n".join(transcript)
            try:
                decision = self._call_llm_with_retry(prompt)
            except BudgetExceededError:
                return OrchestratorResult(
                    status="HALTED_BUDGET",
                    final_answer="Halted due to budget limit.",
                    steps_taken=steps - 1,
                    tokens_used=self.budget.tokens_used,
                    usd_spent=self.budget.usd_spent,
                    handoffs=tuple(handoffs),
                )

            action = str(decision["action"])
            if action == "FINISH":
                return OrchestratorResult(
                    status="COMPLETED",
                    final_answer=str(decision.get("answer", "")),
                    steps_taken=steps,
                    tokens_used=self.budget.tokens_used,
                    usd_spent=self.budget.usd_spent,
                    handoffs=tuple(handoffs),
                )

            if action == "TOOL":
                tool_name = str(decision["tool_name"])
                args = dict(decision.get("args") or {})
                output = self.tools.call(tool_name, args)
                tool_outputs.append(f"raw_tool:{tool_name}={output}")
                transcript.append(f"tool:{tool_name}:{output}")
                continue

            if action == "DELEGATE":
                worker_name = str(decision["worker"])
                worker_goal = str(decision.get("goal", goal))
                handoff = self.build_handoff(worker_name, worker_goal, transcript, tool_outputs)
                handoffs.append(handoff)
                worker_summary = self.workers[worker_name].run_task(handoff)
                transcript.append(f"worker:{worker_name}:{worker_summary}")
                continue

            raise ValueError(f"Unsupported action: {action}")
