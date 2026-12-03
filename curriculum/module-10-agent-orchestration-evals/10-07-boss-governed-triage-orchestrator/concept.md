# Boss Fight: Governed Multi-Agent & MCP Triage Orchestrator

Your capstone unifies Track 3 into a production-ready **Governed Multi-Agent & MCP Triage Orchestrator** across four modules (`knowledge.py`, `mcp_tools.py`, `checkpoint.py`, `orchestrator.py`).

## 1. Multi-Tenant RAG Retrieval (`knowledge.py`)

* `KnowledgeChunk`: `chunk_id`, `doc_id`, `tenant_id`, `allowed_roles: tuple[str, ...]`, `text`, `visibility: Literal["tenant", "public"] = "tenant"`.
* `TenantKnowledgeBase.search(query, *, tenant_id, role, top_k=3) -> list[RetrievedChunk]`:
  * **Pre-retrieval ACL filter:** Include chunks ONLY if `(chunk.visibility == "public" or chunk.tenant_id == tenant_id)` AND `(not chunk.allowed_roles or role in chunk.allowed_roles)`. Never allow unauthorized tenant chunks into scoring or results.
  * Rank matching chunks deterministically by query token overlap (`[a-z0-9]{2,}`) descending, breaking ties by `chunk_id` ascending.
* `verify_citations(answer_text, cited_doc_ids, retrieved_chunks) -> bool`:
  * Returns `True` only when `cited_doc_ids` is non-empty, every cited ID belongs to `retrieved_chunks`, and answer content words overlap with the cited chunk texts.

## 2. Hardened MCP Tool Runtime (`mcp_tools.py`)

* `McpToolError(RuntimeError)`, `TenantIsolationError(McpToolError)`, `PromptInjectionError(McpToolError)`.
* `scan_prompt_injection(text: str) -> str | None`:
  * Detects `"ignore_instructions"`, `"system_override"`, `"reveal_system_prompt"`, `"bypass_policy"`, `"disregard_guardrails"`.
* `HardenedMcpRegistry`:
  * `register(name, arg_model, handler, *, high_impact: bool = False)` (arg models use Pydantic `ConfigDict(extra="forbid")`).
  * `is_high_impact(name: str) -> bool` (raises `McpToolError` if unknown).
  * `call(name, raw_args, *, caller_tenant_id: str) -> str`:
    * Validates `raw_args` with `arg_model.model_validate(raw_args)`.
    * Enforces tenant isolation: if validated args have `tenant_id` and `args.tenant_id != caller_tenant_id`, raise `TenantIsolationError`.
    * Scans string arguments and the returned output via `scan_prompt_injection`; raise `PromptInjectionError` if any rule triggers.

## 3. Persistent HITL Checkpoints (`checkpoint.py`)

* `SqliteTriageStore(db_path=":memory:")`: `save(snapshot: TriageSnapshot)`, `load(run_id: str) -> TriageSnapshot` (raises `CheckpointNotFoundError` if absent), `close()`.
* `TriageSnapshot` stores `run_id`, `tenant_id`, `role`, `status`, `steps_used`, `tokens_used`, `usd_spent: Decimal`, `handoff_summaries`, `executed_action_ids`, `citations`, `final_answer`, `pending_action: PendingMcpAction | None`.

## 4. Orchestrator & CI Eval Gate (`orchestrator.py`)

* `GovernedTriageOrchestrator.start(run_id, tenant_id, role, goal) -> TriageSnapshot`:
  * Drives `Supervisor -> Workers` steps under `TriageBudget(max_steps, max_tokens, max_usd)` with minimal `WorkerHandoffDTO` (`scoped_facts` capped at 3 items x 180 chars) and ping-pong cycle protection (`ESCALATED_PING_PONG`).
  * Charges every LLM call's tokens and `Decimal` USD atomically (`HALTED_BUDGET` on breach).
  * Before executing any `high_impact=True` MCP tool call, persists `status="WAITING_APPROVAL"` with `pending_action` and pauses without executing it.
* `GovernedTriageOrchestrator.resume(run_id, *, approve: bool) -> TriageSnapshot`:
  * Idempotent replay: already `COMPLETED` (with `approve=True`) or `REJECTED` (with `approve=False`) returns immediately without re-executing tools.
  * On `approve=True`, executes the pending MCP tool once (recording `action_id`), then resumes the supervisor loop until `COMPLETED`.
* `evaluate_triage_suite(cases, observations, policy, *, k=3) -> EvalReport`:
  * Computes `mean_recall_at_k`, `mean_mrr_at_k`, `mean_groundedness`, `tool_accuracy`, `p95_latency_ms`, and `total_cost_usd` (`Decimal`), returning `EvalReport(passed, failed_gates, summary)`.
