# Boss Fight: Governed Multi-Agent & MCP Triage Orchestrator

Your capstone unifies Track 3 into a production-ready **Governed Multi-Agent & MCP Triage Orchestrator** across four modules (`knowledge.py`, `mcp_tools.py`, `checkpoint.py`, `orchestrator.py`).

## FDE Production Synthesis

An FDE customer deployment succeeds or fails on the **harness** wrapping the model, not the model weight alone. This boss fight combines every production safeguard from Track 3 into a single auditable runtime:

* **Least-Privilege Data & Tool Boundaries:** Pre-retrieval ACL filtering (`knowledge.py`) keeps cross-tenant data out of scoring and context, while strict Pydantic schemas (`extra="forbid"`, with zero identity fields), server-bound `CallerContext`, and prompt-injection scanning (`mcp_tools.py`) prevent confused-deputy and indirect-injection attacks.
* **Bounded Sub-Loop Orchestration:** `Supervisor -> Workers` exchanges compact `WorkerHandoffDTO` payloads (`scoped_facts` capped at `3 x 180` chars) to prevent quadratic token growth, detects `A <-> B` ping-pong cycles, and meters every LLM call atomically in `Decimal` USD (`HALTED_BUDGET`).
* **Durable HITL Governance & Traceability:** Risk-tiered high-impact MCP mutations pause at a durable SQLite checkpoint (`WAITING_APPROVAL`) with exact `PendingMcpAction` details, execute strictly *after* approval with idempotent `action_id` tracking, and record verifiable run telemetry (`steps_used`, `tokens_used`, `usd_spent`, `citations`, `handoff_summaries`) analogous to OpenTelemetry `Session -> Trace -> Span` records.
* **CI Release Gates:** Offline suite evaluation (`evaluate_triage_suite`) computes real retrieval, lexical groundedness (`compute_groundedness`), ordered tool trajectory (`expected_tool_sequence`), `p95` latency, total USD spend, and `max_cost_regression_ratio` gates before any prompt or routing change ships.

## 1. Multi-Tenant RAG Retrieval Contract (`knowledge.py`)

* Models: `KnowledgeChunk(chunk_id, doc_id, tenant_id, allowed_roles, text, visibility="tenant")` (`visibility` is `"tenant"` or `"public"`) and `RetrievedChunk(chunk_id, doc_id, tenant_id, text, score)`.
* `TenantKnowledgeBase.search(query, *, tenant_id, role, top_k=3) -> list[RetrievedChunk]`:
  * **Pre-retrieval ACL invariant:** Filter chunks *before* scoring so only chunks satisfying `(chunk.visibility == "public" or chunk.tenant_id == tenant_id)` AND `(not chunk.allowed_roles or role in chunk.allowed_roles)` participate in scoring or results. Require `top_k >= 1` (else `ValueError`).
  * **Tokenization & ranking contract:** Extract lowercase tokens via `r"[a-z0-9]{2,}"` (`_TOKEN_RE` in `knowledge.py`, excluding `_STOPWORDS`), allowing 2-character domain tokens to remain searchable in triage retrieval. Score by query-token overlap (`> 0`), sorting by overlap descending and `chunk_id` ascending.
* `verify_citations(answer_text, cited_doc_ids, retrieved_chunks) -> bool`:
  * Using the same `[a-z0-9]{2,}` tokenization and `_STOPWORDS` exclusion, return `True` only when `cited_doc_ids` is non-empty, every cited ID appears in `retrieved_chunks`, and non-empty answer tokens overlap with the cited chunk texts.

## 2. Hardened MCP Tool Runtime Contract (`mcp_tools.py`)

* Errors & identity: `McpToolError(RuntimeError)`, `ToolPolicyError(McpToolError, PermissionError)`, `PromptInjectionError(McpToolError)`, and `CallerContext(tenant_id: str, actor_id: str = "triage-agent")` representing authenticated server-bound caller identity.
* **M09 Confused-Deputy invariant:** Tool argument schemas (`LookupTicketArgs(ticket_id)`, `EscalateIncidentArgs(ticket_id, severity)`) enforce `ConfigDict(extra="forbid")` and **never** declare `tenant_id` or `actor_id`. Handlers (`handler(validated_args, ctx: CallerContext) -> str`) must derive tenant scope exclusively from `ctx.tenant_id`.
* `scan_prompt_injection(text: str) -> str | None`: returns the matched rule name (`"ignore_instructions"`, `"system_override"`, `"reveal_system_prompt"`, `"bypass_policy"`, `"disregard_guardrails"`) or `None`.
* `HardenedMcpRegistry`:
  * `register(name, arg_model, handler, *, high_impact=False)` and `is_high_impact(name: str) -> bool` (raising `McpToolError` if unregistered).
  * `call(name, raw_args, ctx: CallerContext) -> str` invariants:
    * Reject blank `ctx.tenant_id` with `ToolPolicyError` and unregistered tool names with `McpToolError`.
    * Reject `"tenant_id"` or `"actor_id"` inside `raw_args` immediately with `ToolPolicyError` *before* Pydantic schema validation so identity spoofing fails deterministically.
    * Validate `raw_args` via `arg_model.model_validate(raw_args)` (raising Pydantic `ValidationError` on invalid shapes/extras).
    * Scan all string inputs and the handler's returned string via `scan_prompt_injection`, raising `PromptInjectionError` on any match.

## 3. Persistent HITL Checkpoints Contract (`checkpoint.py`)

* `TriageStatus`: `"RUNNING"`, `"WAITING_APPROVAL"`, `"COMPLETED"`, `"REJECTED"`, `"HALTED_BUDGET"`, `"ESCALATED_PING_PONG"`.
* `PendingMcpAction(action_id, step, worker_name, tool_name, args={})` and `TriageSnapshot(run_id, tenant_id, role, goal, status, steps_used=0, tokens_used=0, usd_spent=Decimal("0"), handoff_summaries=[], executed_action_ids=[], citations=[], final_answer="", pending_action=None)` (`extra="forbid"`).
* `SqliteTriageStore(db_path=":memory:")`: provides `save(snapshot)` (atomic upsert), `load(run_id)` (raising `CheckpointNotFoundError` if missing), and `close()`.

## 4. Orchestrator & CI Eval Gate Contract (`orchestrator.py`)

* `GovernedTriageOrchestrator(planner, workers, kb, mcp, store, budget, max_ping_pong=2)` (`TriageBudget(max_steps, max_tokens, max_usd)`, `SupervisorPlannerPort`, `WorkerExecutorPort`, `PlannerDecision`, `WorkerHandoffDTO`):
  * **Budget & DTO isolation invariants (`start`):** Enforce step, token, and `Decimal` USD ceilings before advancing (`status="HALTED_BUDGET"` without overspend); build minimal `WorkerHandoffDTO` payloads (`scoped_facts` limited to at most `3` non-blank entries of `<= 180` chars); detect alternating `A <-> B` ping-pong transitions reaching `>= max_ping_pong` when the reverse edge has already occurred (`status="ESCALATED_PING_PONG"`); raise `ValueError` on unknown workers.
  * **Pre-execution HITL pause:** Before invoking any `high_impact=True` MCP tool (`mcp.is_high_impact(...)`), persist `status="WAITING_APPROVAL"` with `PendingMcpAction(action_id, step, worker_name, tool_name, args)` and return without executing the tool.
  * **Idempotent resume (`resume(run_id, *, approve)`):** Return immediately with zero extra tool calls if `"COMPLETED"` (`approve=True`) or `"REJECTED"` (`approve=False`); raise `RuntimeError` for incompatible states; transition to `"REJECTED"` on `approve=False`; on `approve=True`, execute the pending tool at most once via `mcp.call(pending.tool_name, pending.args, CallerContext(tenant_id=snapshot.tenant_id, actor_id=pending.worker_name))`, record `action_id` and summary, and continue the planner loop until `"COMPLETED"`.
* **Real CI Eval Gate (`compute_groundedness` & `evaluate_triage_suite`):**
  * Models: `TriageEvalCase(case_id, expected_doc_ids, expected_tool, expected_tool_sequence=[])`, `TriageEvalObservation(case_id, retrieved_doc_ids, chosen_tool, answer_text, cited_doc_ids, context_snippets, latency_ms, cost_usd, tool_trajectory=[])`, `TriageEvalPolicy(min_recall_at_k, min_mrr_at_k, min_groundedness, min_tool_accuracy, max_p95_latency_ms, max_total_cost_usd, max_cost_regression_ratio=None, min_trajectory_accuracy=0.0)`, `EvalSummary(..., trajectory_accuracy, ...)`, `EvalReport(passed, failed_gates, summary)`.
  * `compute_groundedness(answer_text, cited_doc_ids, context_snippets) -> float`: matches `10-05` (`r"[a-z0-9]{3,}"` and `_STOPWORDS`), returning `0.0` if `cited_doc_ids` is empty, any cited ID is missing from `context_snippets`, or answer tokens are empty; otherwise returning `round(len(answer_tokens & cited_tokens) / len(answer_tokens), 4)`.
  * `evaluate_triage_suite(cases, observations, policy, *, k=3, baseline_cost_usd=None) -> EvalReport`: validates non-empty aligned inputs (else `ValueError`), checks ordered tool trajectories (`obs.tool_trajectory == case.expected_tool_sequence` when `expected_tool_sequence` is non-empty, else `obs.chosen_tool == case.expected_tool`), computes exact `Decimal` cost, and reports any breached gates among `"recall_at_k"`, `"mrr_at_k"`, `"groundedness"`, `"tool_accuracy"`, `"trajectory_accuracy"`, `"p95_latency_ms"`, `"max_total_cost_usd"`, and `"cost_regression"` (`baseline_cost_usd is not None` and `policy.max_cost_regression_ratio is not None` and `total_cost_usd > baseline_cost_usd * policy.max_cost_regression_ratio`).

## Recommended FDE Reading

* [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
* [Semantic Conventions for GenAI Agent & Framework Spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)
* [What is AI Orchestration? How It Works and the Common Patterns](https://outcomeschool.com/blog/ai-orchestration)
