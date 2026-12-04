# Bug Hunt: Runaway Tool Loops, Context Explosion & Retry Budget Bypass

Inspect `incident.log` and `orchestrator.py`. There are **no stub markers**—this orchestrator already handles clean single-pass runs, yet three production incidents (`inc-9041`, `inc-9042`, `inc-9043`) occurred under transient failures, retries, and multi-step delegations.

Your triage task is to correlate the telemetry symptoms in `incident.log` with the execution paths in `orchestrator.py` and restore the orchestrator's safety invariants.

## FDE Loop Failure Matrix

In production FDE engagements, runaway agent incidents consistently map onto three rows of the **Loop Failure Matrix**:

* **Repeating & Endless Loops:** After a transient timeout or stale observation, an LLM proposes the exact same tool call repeatedly. Without canonical duplicate-call detection and hard step ceilings, a flaky dependency turns into dozens of redundant executions.
* **Forgetting & Expensive Loops:** Forwarding raw transcripts and unbounded tool blobs across worker handoffs explodes payload sizes, drives quadratic token growth, and pollutes downstream worker context.
* **Silent Retry Cost Leaks:** Metering only *successfully parsed* LLM payloads lets malformed-output retries silently burn multiples of the customer's `max_usd` ceiling without triggering `Session -> Trace -> Span` budget alerts.

## Behavioral Contracts & Production Invariants (`orchestrator.py`)

Preserve the public classes and types (`BudgetTracker`, `BudgetExceededError`, `LlmResponse`, `WorkerHandoffDTO`, `OrchestratorResult`, `RunStatus`, `AgentOrchestrator`) and ensure all of the following invariants hold:

* **Bounded Loop & Duplicate Tool-Call Invariant:**
  * `AgentOrchestrator.run(goal: str) -> OrchestratorResult` must respect `max_steps`: if the run exhausts `max_steps` without completing, terminate cleanly with `status = "HALTED_STEP_LIMIT"`.
  * Before executing any `"TOOL"` action via `tools.call(...)`, check canonical `(tool_name, args)` repetition (invariant to dictionary key insertion order). Once the same canonical tool invocation exceeds `max_duplicate_tool_calls` (default `2`), halt immediately **without** calling the tool and return `status = "HALTED_LOOP"`.
* **Handoff Context Isolation Invariant:**
  * `WorkerHandoffDTO.context_items` produced for a `"DELEGATE"` step must contain **at most `max_handoff_items`** (default `3`) compact summary strings, each truncated to `<= 160` characters.
  * Raw `tool_outputs` blobs must remain isolated from `WorkerHandoffDTO.context_items` so oversized tool payloads never cross the worker boundary.
* **Non-Bypassable LLM Metering Invariant:**
  * Every response returned by `llm.complete(...)`—including malformed or non-JSON responses that trigger retries up to `max_retries`—must charge its `tokens_used` and `Decimal` `cost_usd` to `BudgetTracker` immediately upon receipt.
  * If charging would breach `max_tokens` or `max_usd`, `BudgetTracker.charge(...)` raises `BudgetExceededError` without mutating counters past configured ceilings, and `run()` catches it to return `status = "HALTED_BUDGET"` with accurate `steps_taken`, `tokens_used`, and `usd_spent`.

## Recommended FDE Reading

* [Writing effective tools for agents — with agents — Anthropic](https://www.anthropic.com/research/writing-tools-for-agents)
* [Semantic Conventions for GenAI Agent & Framework Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)
* [What is AI Agent Observability? Traces, Spans, and Metrics Explained](https://outcomeschool.com/blog/ai-agent-observability)
