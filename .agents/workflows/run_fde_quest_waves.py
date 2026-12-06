"""Programmatic Antigravity workflow for orchestrating FDE Quest Waves 1..4 + Final Independent Review."""

import json

PREP_SCHEMA = {
    "type": "object",
    "properties": {
        "wave": {"type": "string"},
        "ready": {"type": "boolean"},
        "notes": {"type": "string"},
    },
    "required": ["wave", "ready", "notes"],
}

WORKER_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "targetId": {"type": "string"},
        "dir": {"type": "string"},
        "stageIds": {"type": "array", "items": {"type": "string"}},
        "checksPassed": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["targetId", "dir", "stageIds", "checksPassed", "summary"],
}

WAVE_VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "wave": {"type": "string"},
        "passed": {"type": "boolean"},
        "commitSha": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["wave", "passed", "commitSha", "summary"],
}

FINAL_AUDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "totalModules": {"type": "integer"},
        "totalStages": {"type": "integer"},
        "totalBosses": {"type": "integer"},
        "portfolioGates": {"type": "array", "items": {"type": "integer"}},
        "allTestsPassed": {"type": "boolean"},
        "ruffPassed": {"type": "boolean"},
        "frontendBuildPassed": {"type": "boolean"},
        "todoCount": {"type": "integer"},
        "spoilerCount": {"type": "integer"},
        "hiddenContractCount": {"type": "integer"},
        "waveCommitShas": {"type": "object"},
        "findings": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": [
        "totalModules",
        "totalStages",
        "totalBosses",
        "portfolioGates",
        "allTestsPassed",
        "ruffPassed",
        "frontendBuildPassed",
        "todoCount",
        "spoilerCount",
        "hiddenContractCount",
        "waveCommitShas",
        "findings",
        "summary",
    ],
}

GLOBAL_RULES = (
    "GLOBAL CONSTRAINTS:\n"
    "- Work strictly inside ~/Projects/python-terminal-quest on branch `v2-ai-agentic-platform` (NEVER touch `main` or ~/Projects/java-terminal-quest).\n"
    "- Follow `.agents/skills/v2-curriculum-author/SKILL.md`.\n"
    "- Zero new third-party Python dependencies (`pytest` stays 100% offline & deterministic).\n"
    "- Every coding `starter/` MUST fail `pytest` (never SYNTAX); every coding `solution/` MUST pass `pytest` with 0 ruff diagnostics (`--select E,F,B,UP --ignore E501`).\n"
    "- Zero `# TODO` stubs in `BUG_HUNT` and `LEGACY_REFACTOR` starters; zero solution spoilers in `concept.md`; zero hidden literal contracts in `tests/` (document every expected key/reason/status/exception in BOTH `concept.md` and `starter/` docstrings).\n"
    "- Exact 3 distinct progressive Socratic hints in `hints.yaml` on every coding stage; valid `assessment` schema (4+ balanced options) on every `BRIEFING`, `PR_REVIEW`, and `TRADE_OFF_QUIZ` stage.\n"
    "- Do NOT run `git commit` inside parallel workers; only the Wave Verifier commits.\n"
)

# ============================================================================
# WAVE FDE-1
# ============================================================================
phase("Wave FDE-1: Prep Legacy Stage Archive & Clean Old Slots")
w1_prep = await agent(
    prompt=(
        "Prepare `curriculum/` for Wave FDE-1 on branch `v2-ai-agentic-platform`:\n"
        "1. Copy the existing `curriculum/module-00-python-fast-track` through `curriculum/module-10-agent-orchestration-evals` "
        "into `.tmp_v2_source/` so Wave FDE-1 parallel workers can read and reuse tested stages cleanly.\n"
        "2. Remove all existing `curriculum/module-*` directories so Wave FDE-1 workers can write the clean new FDE module folders "
        "(`module-00-python-backend-essentials`, `module-05-rag-customer-data`, `module-06-ai-agents-mcp`, "
        "`module-08-evals-observability`, `module-09-ai-safety-security`, `module-12-ai-system-design-infra`) without duplicate lesson IDs.\n"
        "3. Do NOT edit `src/`, `web/`, or `tests/` here."
    ),
    schema=PREP_SCHEMA,
    role="Wave FDE-1 Prep Supervisor",
)
if not w1_prep["ready"]:
    raise RuntimeError(f"Wave FDE-1 prep failed: {w1_prep['notes']}")

WAVE_1_WORKERS = [
    {
        "targetId": "module-00",
        "dir": "curriculum/module-00-python-backend-essentials",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-00-python-backend-essentials/`.\n"
            "Read reusable source stages from `.tmp_v2_source/` and build the 10-stage Optional Appendix `module-00` "
            "(moduleId: `module-00`, moduleTitle: `Module 0: Python & Backend Essentials`):\n"
            "- `00-01` (`BRIEFING`): Modern Python 3.13 & Production Backend Mental Model.\n"
            "- `00-02` (`PYTEST_TDD`): `Decimal`, `match`/`case`, `@dataclass(frozen=True, slots=True)`, `Protocol` & exception chaining (reusing best of `.tmp_v2_source/module-00-*/00-02-*` + `00-04-*`).\n"
            "- `00-03` (`PYTEST_TDD`): Streaming `yield` generators, `pathlib.Path`, `@contextmanager` & atomic `os.replace` I/O (from `.tmp_v2_source/module-00-*/00-05-*`).\n"
            "- `00-04` (`PYTEST_TDD`): Pydantic v2 (`TypeAdapter`, `ConfigDict`, `SecretStr`) & `pytest` Fakes (from `.tmp_v2_source/module-01-*/01-03-*` + `01-04-*`).\n"
            "- `00-05` (`LEGACY_REFACTOR`): Legacy Billing God-Function Refactor (preserved from `.tmp_v2_source/module-01-*/01-06-*`, zero `# TODO`).\n"
            "- `00-06` (`BUG_HUNT`): Asyncio `TaskGroup`, `Semaphore` leak & connect/read timeout hunt (preserved from `.tmp_v2_source/module-02-*/02-06-*`, zero `# TODO`).\n"
            "- `00-07` (`PERF_BUDGET`): SQLAlchemy 2.0 Zero-N+1 & Zero-Downtime Expand-and-Contract Backfill (preserved from `.tmp_v2_source/module-03-*/03-06-*`).\n"
            "- `00-08` (`FASTAPI`): Production FastAPI layered service, RFC 9457, `contextvars` & SSE streaming (distilled from `.tmp_v2_source/module-04-*/04-02..04-05`).\n"
            "- `00-09` (`BUG_HUNT`): Distributed Resilience & `SIGTERM` graceful worker drain (preserved from `.tmp_v2_source/module-05-*/05-06-*`, zero `# TODO`).\n"
            "- `00-10` (`BOSS`, xp: 200): Production Python Field Survival Capstone combining typing, async, FastAPI/SSE & clean shutdown.\n"
            "Verify every stage's starter fails and solution passes via isolated CurriculumLoader/PytestGrader + ruff."
        ),
    },
    {
        "targetId": "module-05",
        "dir": "curriculum/module-05-rag-customer-data",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-05-rag-customer-data/`.\n"
            "Relocate & upgrade `.tmp_v2_source/module-08-multitenant-rag/` into 6 stages (`05-01`..`05-06`, moduleId: `module-05`, "
            "moduleTitle: `Module 5: RAG & Grounding on Customer Data`, xp: 250 on BOSS `05-06`):\n"
            "- `05-01` (`BRIEFING`): RAG end-to-end (embeddings, ANN/HNSW, sparse vs dense, HyDE, ColBERT, OCR/image embeddings, Agentic RAG, GraphRAG, Vectorless RAG).\n"
            "- `05-02` (`AI_SYSTEMS`): Chunking strategies, inverted index + Okapi BM25, hybrid search + RRF & Contextual Retrieval.\n"
            "- `05-03` (`AI_SYSTEMS`): Multi-tenant pre-retrieval ACL isolation + query rewriting / multi-query retrieval & reranker scoring.\n"
            "- `05-04` (`AI_SYSTEMS`): Embedding cache, semantic caching & grounded citations (`[doc_id:idx]`) + abstention.\n"
            "- `05-05` (`WRITE_THE_TEST`): Mutation-validated regression suite proving zero cross-tenant leakage & hallucinated-citation rejection.\n"
            "- `05-06` (`BOSS`, xp: 250): Customer Multi-Tenant Hybrid RAG Engine (with mini GraphRAG entity-link boost & all literal `reason` contracts explicitly documented in both `concept.md` and `starter/` docstrings).\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-06",
        "dir": "curriculum/module-06-ai-agents-mcp",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-06-ai-agents-mcp/`.\n"
            "Relocate & upgrade reusable MCP + Orchestration assets from `.tmp_v2_source/module-09-*` and `.tmp_v2_source/module-10-*` into 6 stages "
            "(`06-01`..`06-06`, moduleId: `module-06`, moduleTitle: `Module 6: AI Agents, Tool Use & MCP`):\n"
            "- `06-01` (`BRIEFING`): AI Agents, Function Calling, Constrained Decoding, ReAct vs Plan-and-Execute vs Reflection, Agent Memory, MCP, Agent Skills, OKF, Multi-Agent/SubAgents, Computer-Use, Browser & Deep Research Agents.\n"
            "- `06-02` (`AI_SYSTEMS`): Function calling schema enforcement, constrained decoding validator & ReAct / Plan-and-Execute loop with agent memory.\n"
            "- `06-03` (`AI_SYSTEMS`): Offline MCP (JSON-RPC 2.0) server & client (`initialize`, `tools/list`, `tools/call`, `resources/read`) + Agent Skills progressive loader.\n"
            "- `06-04` (`AI_SYSTEMS`): Multi-agent Supervisor -> SubAgents orchestration with typed DTO handoffs, ping-pong detection & HITL checkpointing.\n"
            "- `06-05` (`PR_REVIEW`): Auditing an unsafe agent/MCP diff (Confused Deputy, unbounded history dump, destructive tool lacking HITL).\n"
            "- `06-06` (`BOSS`, xp: 250): Governed MCP & Multi-Agent Customer Operations Runtime.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-08",
        "dir": "curriculum/module-08-evals-observability",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-08-evals-observability/`.\n"
            "Relocate & upgrade evals/observability assets (`.tmp_v2_source/module-10-*/10-05-*` etc.) into 6 stages "
            "(`08-01`..`08-06`, moduleId: `module-08`, moduleTitle: `Module 8: Evals, Observability & Drift`):\n"
            "- `08-01` (`BRIEFING`): LLM Evaluation metrics/benchmarks, LLM-as-a-Judge biases, RAG & Agent evals, Observability (traces/spans/metrics) & Data vs Concept Drift.\n"
            "- `08-02` (`AI_SYSTEMS`): Deterministic RAG eval harness (`Recall@K`, `MRR@K`, citation faithfulness & regression gate).\n"
            "- `08-03` (`AI_SYSTEMS`): Agent trajectory evals (tool accuracy, step efficiency, goal completion) & calibrated LLM-as-a-Judge rubric scorer.\n"
            "- `08-04` (`AI_SYSTEMS`): Structured AI observability collector (nested spans, trace IDs via `contextvars`, token/cost/latency metrics) & data/concept drift detector.\n"
            "- `08-05` (`TRADE_OFF_QUIZ`): Proving ROI to enterprise customers (baselines before coding, shadow-mode go-live criteria, diagnosing drift vs model regression).\n"
            "- `08-06` (`BOSS`, xp: 250): Production AI Eval & Observability Release Gate.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-09",
        "dir": "curriculum/module-09-ai-safety-security",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-09-ai-safety-security/`.\n"
            "Relocate & upgrade `.tmp_v2_source/module-06-appsec-owasp/` + `.tmp_v2_source/module-09-mcp-tool-security/` into 6 stages "
            "(`09-01`..`09-06`, moduleId: `module-09`, moduleTitle: `Module 9: AI Safety, Guardrails & Enterprise Security`):\n"
            "- `09-01` (`BRIEFING`): LLM Guardrails, Direct & Indirect Prompt Injection, Jailbreaking, Data Poisoning, Watermarking & OWASP API/LLM Top 10.\n"
            "- `09-02` (`AI_SYSTEMS`): Input/output guardrails, PII redaction, direct/indirect prompt injection sanitizer & token/policy enforcement.\n"
            "- `09-03` (`PYTEST_TDD`): Enterprise API & tool hardening (BOLA tenant isolation `404`, `extra='forbid'`, `scrypt` timing-safe auth, SSRF guard blocking `169.254.169.254` & `::ffff:` IPv4-mapped IPv6, symlink/path confinement — with every return shape explicitly documented in `concept.md` and `starter/`).\n"
            "- `09-04` (`AI_SYSTEMS`): Watermark/provenance verifier & dataset poisoning/anomaly filter for customer ingestion pipelines.\n"
            "- `09-05` (`BUG_HUNT`): Pre-Go-Live Security Audit (`pr_notes.md` + zero `# TODO` starter) hunting 3 silent flaws: indirect prompt injection via tool output, SSRF redirect bypass, and cross-tenant BOLA leak.\n"
            "- `09-06` (`BOSS`, xp: 250): Hardened Enterprise AI Trust & Tool Security Gateway.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-12",
        "dir": "curriculum/module-12-ai-system-design-infra",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-12-ai-system-design-infra/`.\n"
            "Relocate & upgrade `.tmp_v2_source/module-07-llm-structured-io/` + `.tmp_v2_source/module-04-*/04-05-*` + `.tmp_v2_source/module-05-*/05-03-*` into 6 stages "
            "(`12-01`..`12-06`, moduleId: `module-12`, moduleTitle: `Module 12: AI System Design, Serving & Hardware Infra`):\n"
            "- `12-01` (`BRIEFING`): End-to-End AI System Design, Model Serving, LLM Gateways, GPUs/CUDA Kernels, TPUs, LPUs, NPUs & Cloud vs On-Device Deployment.\n"
            "- `12-02` (`AI_SYSTEMS`): Production LLM Gateway with provider fallback cascade, rate limiting & Decimal USD cost ledger.\n"
            "- `12-03` (`AI_SYSTEMS`): Thread-safe provider Circuit Breaker, idempotency keys & SSE streaming proxy with client disconnect cancellation.\n"
            "- `12-04` (`TRADE_OFF_QUIZ`): Whiteboard architecture with customer architects (Cloud API vs self-hosted GPU vs TPU/LPU/NPU on-device, data residency, failover & blast radius).\n"
            "- `12-05` (`PR_REVIEW`): Reviewing a broken AI gateway diff (missing connect/read timeouts, lock held across I/O, leaked provider secrets).\n"
            "- `12-06` (`BOSS`, xp: 250): End-to-End Multi-Provider Resilient AI Gateway & Serving Router.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "ui-and-domain-badges",
        "dir": "src/pyquest + web/src",
        "prompt": (
            "Update backend models/loader/API (`src/pyquest/domain/models.py`, `src/pyquest/curriculum/loader.py`, `src/pyquest/api/app.py`) "
            "and frontend (`web/index.html`, `web/src/types/api.ts`, `web/src/pages/DashboardPage.tsx`, `web/src/pages/RoadmapPage.tsx`, "
            "`web/src/pages/ModulePage.tsx`, `web/src/pages/LessonWorkspacePage.tsx`, `web/src/components/RoadmapGraphNodes.tsx`, "
            "`web/src/components/RoadmapInspectorDrawer.tsx`, `web/src/components/TopNav.tsx`, `web/src/components/HeroCompanion.tsx`) ONLY:\n"
            "1. Add `badge: str | None = None` and `card_tags: list[str] = Field(default_factory=list)` to `ModuleMeta` and `ModuleGroup`, "
            "read `badge` and `cardTags` in `CurriculumLoader._load_modules_meta`, and propagate them in `_build_module_groups`.\n"
            "2. Mirror `badge?: string | null` and `cardTags?: string[]` in `web/src/types/api.ts`.\n"
            "3. Replace hardcoded `isWeb ? 'Web & AI' : 'Python 3.13'` module badge guessing across `DashboardPage.tsx`, `RoadmapGraphNodes.tsx`, "
            "`RoadmapInspectorDrawer.tsx`, `ModulePage.tsx`, and `LessonWorkspacePage.tsx` with `module.badge` (falling back gracefully only if null), "
            "and use `mod.cardTags` (filtering out generic `'Briefing'` when falling back to lesson tags) so cards NEVER start with `Briefing`.\n"
            "4. On `DashboardPage.tsx` (as well as `RoadmapPage.tsx`), separate `module.optional` (`module-00`) from the main 13-step FDE grid "
            "into a clean collapsible `Optional Appendix // Python & Backend Essentials` section below the main grid so the FDE Steps lead immediately.\n"
            "5. Ensure Display Brand everywhere is `FDE Quest — Forward-Deployed AI Engineering & Applied Systems`.\n"
            "Do NOT edit `curriculum/` or `tests/`."
        ),
    },
]

phase("Wave FDE-1: Author M0, Relocate M5/M6/M8/M9/M12 & Upgrade UI (Parallel)")
w1_results = await parallel(
    WAVE_1_WORKERS,
    lambda w: agent(prompt=w["prompt"], schema=WORKER_RESULT_SCHEMA, workspace="inherit", role=f"FDE-1 {w['targetId']}"),
)
log("Wave FDE-1 workers:", json.dumps(w1_results, ensure_ascii=False))

phase("Wave FDE-1: Integrate, Verify & Commit")
w1_verify = await agent(
    prompt=(
        "Integrate Wave FDE-1 on `v2-ai-agentic-platform`:\n"
        "1. Remove `.tmp_v2_source/` cleanly.\n"
        "2. Update `curriculum/modules-meta.yaml` for the currently present modules (`module-00`, `module-05`, `module-06`, `module-08`, `module-09`, `module-12`) "
        "including `badge`, `cardTags`, `track`, `optional`, `linkedinAngle`, `bossLinkedinAngle`, `reflectionPrompts`.\n"
        "3. Update `curriculum/projects.yaml`, `src/pyquest/rag/evaluator.py`, and `tests/` (`test_curriculum_smoke.py`, `test_api.py`, `test_oracle_rag.py`) "
        "so they accurately match Wave FDE-1's current modules/stages and pass 100%.\n"
        "4. Run `.venv/bin/ruff check .`, strict solution lint, `.venv/bin/pytest -v`, and frontend build "
        "(run `npx tsc --noEmit` in `node:22-alpine` and `npm run build` in `node:22-alpine` or `node:22-slim` if alpine lacks musl rollup).\n"
        "5. Restore `uv.lock` if auto-touched, check `git status --short`, and create one atomic commit on `v2-ai-agentic-platform` "
        "using `git -c user.name='Mateus Marinho' -c user.email='mateusomarinho@gmail.com' commit ...`."
    ),
    schema=WAVE_VERIFY_SCHEMA,
    role="Wave FDE-1 Verifier",
)
if not w1_verify["passed"]:
    raise RuntimeError(f"Wave FDE-1 failed: {w1_verify['summary']}")
log("Wave FDE-1 committed:", w1_verify["commitSha"])

# ============================================================================
# WAVE FDE-2
# ============================================================================
WAVE_2_WORKERS = [
    {
        "targetId": "module-01",
        "dir": "curriculum/module-01-ai-ml-essentials",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-01-ai-ml-essentials/`.\n"
            "Author 6 brand-new stages (`01-01`..`01-06`, moduleId: `module-01`, moduleTitle: `Module 1: AI & ML Essentials for FDEs`):\n"
            "- `01-01` (`BRIEFING`): ML essentials for FDEs (ML overview, supervised vs unsupervised, feature engineering, bias-variance tradeoff, epochs/batches/iterations, neural networks, activations, RL).\n"
            "- `01-02` (`PYTEST_TDD`): Feature engineering, deterministic one-hot encoding & leak-free stratified `train/val/test` splitting.\n"
            "- `01-03` (`PYTEST_TDD`): Confusion matrix, precision, recall, F1 & threshold tuning for imbalanced customer datasets.\n"
            "- `01-04` (`PYTEST_TDD`): Logits, numerically stable `softmax` (log-sum-exp / max-shift), activations (`sigmoid`, `tanh`, `relu`) & 1D/linear gradient descent step.\n"
            "- `01-05` (`TRADE_OFF_QUIZ`): Talking to customer data teams (precision vs recall for fraud/medical triage, spotting data leakage, diagnosing overfitting vs underfitting).\n"
            "- `01-06` (`BOSS`, xp: 250): Customer Churn Evaluation & Baseline ML Diagnostics Pipeline.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-02",
        "dir": "curriculum/module-02-how-llms-work",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-02-how-llms-work/`.\n"
            "Author 6 brand-new stages (`02-01`..`02-06`, moduleId: `module-02`, moduleTitle: `Module 2: How LLMs Work Under the Hood`):\n"
            "- `02-01` (`BRIEFING`): Generative AI, autoregressive models, pretraining, Transformer & Self-Attention, architecture evolution, context window limits, Lost in the Middle & token-level hallucination.\n"
            "- `02-02` (`PYTEST_TDD`): Byte Pair Encoding (BPE) tokenizer trainer/encoder & token-budget estimator.\n"
            "- `02-03` (`PYTEST_TDD`): Dense vector embeddings, cosine similarity, dot-product attention scores & Lost-in-the-Middle context ordering.\n"
            "- `02-04` (`PYTEST_TDD`): Decoding engine implementing greedy decoding, beam search, `temperature`, `top-k`, `top-p` (nucleus) sampling, `stop` tokens & `logprobs` confidence.\n"
            "- `02-05` (`BUG_HUNT`): Token streaming & decoding bug hunt (`incident.log`, zero `# TODO`) fixing broken stop-token partial-match flush, `temperature=0` division crash, and lost-in-the-middle prompt truncation.\n"
            "- `02-06` (`BOSS`, xp: 250): Offline Mini-LLM Decoding, Tokenization & Logprob Telemetry Engine.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-03",
        "dir": "curriculum/module-03-model-selection-routing",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-03-model-selection-routing/`.\n"
            "Author 6 brand-new stages (`03-01`..`03-06`, moduleId: `module-03`, moduleTitle: `Module 3: Model Selection, Routing & Multimodal`):\n"
            "- `03-01` (`BRIEFING`): SLMs vs Frontier Models vs Large Reasoning Models (LRMs), Mixture of Experts (MoE), Multimodal AI & Vision-Language Models (VLMs), latency/cost/data-residency constraints.\n"
            "- `03-02` (`AI_SYSTEMS`): Policy-driven LLM Router selecting SLM vs Frontier vs LRM vs VLM based on task complexity, modality, PII/region residency, latency SLA & USD budget.\n"
            "- `03-03` (`AI_SYSTEMS`): Cascaded routing (cheap SLM first -> escalate to LRM on low logprob/confidence) with budget accounting.\n"
            "- `03-04` (`TRADE_OFF_QUIZ`): Picking the right model for enterprise clients (when an SLM beats a reasoning model, MoE memory vs active-param speed, air-gapped data residency).\n"
            "- `03-05` (`PERF_BUDGET`): Optimizing a naive 'always send to largest LRM' router to cut cost by >=60% and meet p95 latency SLA without dropping accuracy on hard queries.\n"
            "- `03-06` (`BOSS`, xp: 250): Multi-Constraint Enterprise Model Router & Escalation Engine.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-04",
        "dir": "curriculum/module-04-prompt-context-engineering",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-04-prompt-context-engineering/`.\n"
            "Author 6 brand-new stages (`04-01`..`04-06`, moduleId: `module-04`, moduleTitle: `Module 4: Prompt & Context Engineering`):\n"
            "- `04-01` (`BRIEFING`): Prompt Engineering, System Prompts, In-Context Learning, Chain-of-Thought (CoT), Self-Consistency, Prompt Chaining, Tree of Thoughts (ToT), Context Engineering, Compaction & Prompt Caching.\n"
            "- `04-02` (`AI_SYSTEMS`): Prompt chaining, self-consistency majority voting & Pydantic v2 structured output extraction with bounded validation repair loop.\n"
            "- `04-03` (`AI_SYSTEMS`): Context engineering & deterministic Context Compaction (preserving system prompt, pinned facts & recent turns while summarizing stale history under a strict token cap).\n"
            "- `04-04` (`PERF_BUDGET`): Prompt Caching optimizer — restructuring unstable dynamic prompt prefixes (timestamps/shuffled tools) into cache-stable prefixes to hit >=80% simulated prefix cache hit rate and slash input cost.\n"
            "- `04-05` (`PR_REVIEW`): Auditing a brittle production prompt pipeline (dynamic timestamp breaking prompt cache, missing repair-loop cap, PII leaking into system prompt).\n"
            "- `04-06` (`BOSS`, xp: 250): Cache-Aware Context Engineering & Structured Extraction Engine.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-07",
        "dir": "curriculum/module-07-agentic-harness-engineering",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-07-agentic-harness-engineering/`.\n"
            "Author 6 brand-new stages (`07-01`..`07-06`, moduleId: `module-07`, moduleTitle: `Module 7: Agentic Harness, Loop & Graph Engineering`):\n"
            "- `07-01` (`BRIEFING`): Harness Engineering, Loop Engineering, Graph Engineering & how LangChain, LangGraph, Claude Code & Cursor work under the hood (permissions, hooks, verification loops).\n"
            "- `07-02` (`AI_SYSTEMS`): Deterministic Harness Engine implementing `PreToolUse` / `PostToolUse` guard hooks, path/command permission policies & progressive skill disclosure.\n"
            "- `07-03` (`AI_SYSTEMS`): Loop Engineering — bounded agent loop with cycle/repeat-tool detection, shared step/token/USD budget & clean graceful termination.\n"
            "- `07-04` (`AI_SYSTEMS`): Graph Engineering — explicit deterministic state-graph runner (`PLAN -> ACT -> VERIFY -> RETRY/DONE`) with edge guards, state snapshots & independent verifier node.\n"
            "- `07-05` (`BUG_HUNT`): Runaway Coding-Agent Harness (`incident.log`, zero `# TODO`) hunting 3 bugs: `PreToolUse` hook bypassed on aliased tool call, infinite retry loop ignoring budget, and verifier mutating shared state.\n"
            "- `07-06` (`BOSS`, xp: 250): Deterministic Agent Harness, Graph Runtime & Verifier Engine.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
]

phase("Wave FDE-2: Author M1, M2, M3, M4, M7 (Parallel)")
w2_results = await parallel(
    WAVE_2_WORKERS,
    lambda w: agent(prompt=w["prompt"], schema=WORKER_RESULT_SCHEMA, workspace="inherit", role=f"FDE-2 {w['targetId']}"),
)
log("Wave FDE-2 workers:", json.dumps(w2_results, ensure_ascii=False))

phase("Wave FDE-2: Integrate, Verify & Commit")
w2_verify = await agent(
    prompt=(
        "Integrate Wave FDE-2 on `v2-ai-agentic-platform`:\n"
        "1. Add `module-01`, `module-02`, `module-03`, `module-04`, and `module-07` entries (`badge`, `cardTags`, `track`, `linkedinAngle`, `bossLinkedinAngle`, `reflectionPrompts`) "
        "to `curriculum/modules-meta.yaml`.\n"
        "2. Update `tests/test_curriculum_smoke.py` and `tests/test_api.py` counts/assertions for the 11 modules currently present (`M0..M9, M12`) so `pytest -v` passes 100%.\n"
        "3. Run `.venv/bin/ruff check .`, strict solution lint, and `.venv/bin/pytest -v`.\n"
        "4. Restore `uv.lock` if auto-touched and commit Wave FDE-2 atomically on `v2-ai-agentic-platform` "
        "using `git -c user.name='Mateus Marinho' -c user.email='mateusomarinho@gmail.com' commit ...`."
    ),
    schema=WAVE_VERIFY_SCHEMA,
    role="Wave FDE-2 Verifier",
)
if not w2_verify["passed"]:
    raise RuntimeError(f"Wave FDE-2 failed: {w2_verify['summary']}")
log("Wave FDE-2 committed:", w2_verify["commitSha"])

# ============================================================================
# WAVE FDE-3
# ============================================================================
WAVE_3_WORKERS = [
    {
        "targetId": "module-10",
        "dir": "curriculum/module-10-latency-cost-production",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-10-latency-cost-production/`.\n"
            "Author 6 brand-new stages (`10-01`..`10-06`, moduleId: `module-10`, moduleTitle: `Module 10: Latency, Cost & Production Inference`):\n"
            "- `10-01` (`BRIEFING`): Prefill vs Decode, TTFT vs TPOT, GPU memory & KV Cache, PagedAttention, Continuous Batching, Speculative Decoding, Prefill-Decode Disaggregation, Quantization/GGUF & serving engines (`llama.cpp`, Ollama, vLLM, SGLang, TensorRT-LLM).\n"
            "- `10-02` (`PYTEST_TDD`): GPU VRAM & KV Cache memory calculator (model weights by precision FP16/INT8/INT4-GGUF + per-token KV cache growth + max concurrent batch capacity).\n"
            "- `10-03` (`PYTEST_TDD`): Continuous Batching & Prefill-Decode scheduler simulator calculating TTFT, TPOT & throughput vs static batching.\n"
            "- `10-04` (`PERF_BUDGET`): Optimizing an over-budget inference simulator (combining speculative decoding acceptance rate, prefix/KV reuse & quantization tradeoffs to hit TTFT and cost-per-1M-tokens budgets).\n"
            "- `10-05` (`TRADE_OFF_QUIZ`): Serving engine & inference optimization choices for customer hardware (vLLM vs SGLang vs TensorRT-LLM vs llama.cpp/Ollama, PagedAttention fragmentation, disaggregation).\n"
            "- `10-06` (`BOSS`, xp: 250): Production Inference Capacity Planner & Continuous Batching Simulator.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-11",
        "dir": "curriculum/module-11-finetuning-customization",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-11-finetuning-customization/`.\n"
            "Author 6 brand-new stages (`11-01`..`11-06`, moduleId: `module-11`, moduleTitle: `Module 11: Fine-Tuning & Model Customization`):\n"
            "- `11-01` (`BRIEFING`): Fine-Tuning vs Prompting vs RAG, Instruction Tuning, LoRA & QLoRA, Prefix Tuning, Knowledge Distillation, Continual Learning / Catastrophic Forgetting, RLHF & DPO.\n"
            "- `11-02` (`PYTEST_TDD`): Instruction-tuning & DPO preference-pair dataset validator/deduplicator (schema integrity, leakage check against eval set, chosen != rejected, token length caps).\n"
            "- `11-03` (`PYTEST_TDD`): Pure-Python LoRA parameter/VRAM calculator & low-rank adapter math (W' = W + (alpha/r) * B @ A) with exact trainable-parameter ratio & QLoRA 4-bit memory fit check.\n"
            "- `11-04` (`AI_SYSTEMS`): Catastrophic-forgetting regression gate & knowledge-distillation quality/cost evaluator comparing student SLM vs teacher frontier model.\n"
            "- `11-05` (`TRADE_OFF_QUIZ`): FDE decision discipline — when NOT to fine-tune, choosing LoRA vs QLoRA vs Distillation vs DPO, and preventing catastrophic forgetting on customer domains.\n"
            "- `11-06` (`BOSS`, xp: 250): Enterprise Fine-Tuning Readiness, LoRA Sizing & DPO Dataset Gate.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
    {
        "targetId": "module-13",
        "dir": "curriculum/module-13-realtime-voice-ai",
        "prompt": (
            f"{GLOBAL_RULES}\n"
            "STRICT FILE BOUNDARY: Write ONLY inside `curriculum/module-13-realtime-voice-ai/`.\n"
            "Author 6 brand-new stages (`13-01`..`13-06`, moduleId: `module-13`, moduleTitle: `Module 13: Real-Time Voice AI Capstone`):\n"
            "- `13-01` (`BRIEFING`): Real-Time Voice AI architecture — Cascaded (ASR->LLM->TTS) vs Speech-to-Speech, Half- vs Full-Duplex, WebRTC vs WebSocket, SIP/RTP, DTMF, voicemail detection, warm human transfer & scaling/cost-per-minute.\n"
            "- `13-02` (`AI_SYSTEMS`): Turn-taking & dynamic endpointing state machine handling silence vs model-based turn detection, thinking pauses, incomplete phone numbers/emails & backchannel filtering (`mm-hmm`, `yeah`).\n"
            "- `13-03` (`AI_SYSTEMS`): Barge-in & conversational memory truncation engine — distinguishing real interruption from cough/noise, stopping playback immediately, truncating assistant memory strictly to spoken audio offset & recovering from false interruptions.\n"
            "- `13-04` (`PERF_BUDGET`): Voice-to-Voice latency budget & streaming pipeline (Time-to-First-Audio / TTFA, incremental sentence chunking into TTS, speculative generation, filler phrases & hiding slow tool-call latency).\n"
            "- `13-05` (`AI_SYSTEMS`): Voice prompt & telephony controller (pronunciation dictionaries, ASR keyword boosting, language switching, structured date/number confirmation, DTMF/voicemail/human handoff & simulated-caller automated eval runner + cost-per-minute calculator).\n"
            "- `13-06` (`BOSS`, xp: 250): End-to-End Real-Time Voice AI Agent Runtime & Simulated Caller Eval Suite.\n"
            "Verify all 6 stages with isolated PytestGrader/TestClient + ruff."
        ),
    },
]

phase("Wave FDE-3: Author M10, M11, M13 (Parallel)")
w3_results = await parallel(
    WAVE_3_WORKERS,
    lambda w: agent(prompt=w["prompt"], schema=WORKER_RESULT_SCHEMA, workspace="inherit", role=f"FDE-3 {w['targetId']}"),
)
log("Wave FDE-3 workers:", json.dumps(w3_results, ensure_ascii=False))

phase("Wave FDE-3: Integrate, Verify & Commit")
w3_verify = await agent(
    prompt=(
        "Integrate Wave FDE-3 on `v2-ai-agentic-platform`:\n"
        "1. Add `module-10`, `module-11`, and `module-13` entries to `curriculum/modules-meta.yaml`.\n"
        "2. Update `tests/test_curriculum_smoke.py` and `tests/test_api.py` for all 14 modules (`M0..M13`, 88 stages).\n"
        "3. Run `.venv/bin/ruff check .`, strict solution lint, and `.venv/bin/pytest -v`.\n"
        "4. Restore `uv.lock` if auto-touched and commit Wave FDE-3 atomically on `v2-ai-agentic-platform` "
        "using `git -c user.name='Mateus Marinho' -c user.email='mateusomarinho@gmail.com' commit ...`."
    ),
    schema=WAVE_VERIFY_SCHEMA,
    role="Wave FDE-3 Verifier",
)
if not w3_verify["passed"]:
    raise RuntimeError(f"Wave FDE-3 failed: {w3_verify['summary']}")
log("Wave FDE-3 committed:", w3_verify["commitSha"])

# ============================================================================
# WAVE FDE-4
# ============================================================================
phase("Wave FDE-4: Global Sync, 3 FDE Portfolio Gates, Hero Tiers, RAG Oracle, Build & Commit")
w4_verify = await agent(
    prompt=(
        "Execute Wave FDE-4 Global Sync on `v2-ai-agentic-platform`:\n"
        f"Prior wave commits: W1={w1_verify['commitSha']}, W2={w2_verify['commitSha']}, W3={w3_verify['commitSha']}.\n"
        "1. `curriculum/modules-meta.yaml`: Complete, consistent metadata for `module-00` (`optional: true`, `badge: 'Python Spine'`, `shareMode: 'field_notes'`) "
        "and `module-01`..`module-13` (accurate `track`, `badge`, curated `cardTags`, `linkedinAngle`, `bossLinkedinAngle`, `reflectionPrompts`).\n"
        "2. `curriculum/projects.yaml`: 3 Portfolio Gates with `requiredModulesCompleted: [5, 9, 13]` (counting core FDE modules M1..M13), each including a 1-Page FDE Pilot Spec:\n"
        "   - Gate #1 (After M5): *Multi-Tenant RAG & Context Engineering Pilot*\n"
        "   - Gate #2 (After M9): *Hardened MCP Agent, Deterministic Harness & Eval Suite*\n"
        "   - Gate #3 (After M13): *Production AI Gateway & Real-Time Voice AI Deployment*\n"
        "3. `src/pyquest/persistence/store.py` & `web/src/components/HeroCompanion.tsx`: Update `HERO_TIERS` thresholds cleanly to `[0, 3, 6, 10, 13]` "
        "with top tier `'Principal Forward-Deployed AI Engineer'`, and ensure `src/pyquest/api/app.py` / `RoadmapPage.tsx` gate mappings match `[5, 9, 13]`.\n"
        "4. `src/pyquest/rag/evaluator.py` & `tests/` (`test_curriculum_smoke.py`, `test_api.py`, `test_assessments.py`, `test_grader_diagnostics.py`, `test_oracle_rag.py`): "
        "Sync all test assertions and RAG eval benchmark cases to the 14 modules / 88 stages / 14 BOSS stages / 3 gates `[5, 9, 13]`.\n"
        "5. Remove stale v1 audit docs (`docs/CURRICULUM_AUDIT.md`, `docs/LINKEDIN_POSTS_AUDIT.md`) if present, update `README.md` with FDE Quest positioning, "
        "13-Step + Optional Python Spine map, and `Built With Its Own Agent Harness (.agents/)` section.\n"
        "6. Run `.venv/bin/ruff check .`, strict solution lint (`M01..M13`), `.venv/bin/pytest -v`, and frontend build "
        "(run `npx tsc --noEmit` in `node:22-alpine` and `npm run build` in `node:22-alpine` or `node:22-slim`).\n"
        "7. Restore `uv.lock` if auto-touched and commit Wave FDE-4 atomically on `v2-ai-agentic-platform` "
        "using `git -c user.name='Mateus Marinho' -c user.email='mateusomarinho@gmail.com' commit ...`."
    ),
    schema=WAVE_VERIFY_SCHEMA,
    role="Wave FDE-4 Global Integrator",
)
if not w4_verify["passed"]:
    raise RuntimeError(f"Wave FDE-4 failed: {w4_verify['summary']}")
log("Wave FDE-4 committed:", w4_verify["commitSha"])

# ============================================================================
# FINAL INDEPENDENT READ-ONLY REVIEW
# ============================================================================
phase("Final Independent Read-Only Review")
audit = await agent(
    prompt=(
        "Perform a STRICT READ-ONLY Final Independent Audit on branch `v2-ai-agentic-platform` (do NOT edit any files or commit):\n"
        f"Wave commit SHAs: W1={w1_verify['commitSha']}, W2={w2_verify['commitSha']}, W3={w3_verify['commitSha']}, W4={w4_verify['commitSha']}.\n"
        "1. Verify via `CurriculumLoader` and `git`: 14 modules (`module-00..module-13`), 88 stages (`10` in M0 + `6` in each M1..M13), 14 BOSS stages, 3 Portfolio Gates `[5, 9, 13]`.\n"
        "2. Run `.venv/bin/ruff check .` (0 errors) and strict solution lint across `M01..M13` (`--select E,F,B,UP --ignore E501`).\n"
        "3. Run `.venv/bin/pytest -v` (100% pass).\n"
        "4. Verify frontend build (`npx tsc --noEmit` in `node:22-alpine` and `npm run build` in `node:22-alpine` or `node:22-slim`).\n"
        "5. Verify 0 `# TODO`s in all `BUG_HUNT` & `LEGACY_REFACTOR` starters, 0 solution spoilers in all 88 `concept.md` files, and 0 undocumented literal contracts in `tests/`.\n"
        "6. Verify `git status --short` is clean, `main` is untouched, and return the complete audit report with `waveCommitShas`."
    ),
    schema=FINAL_AUDIT_SCHEMA,
    role="Final Independent Auditor",
)
log("Final Audit:", json.dumps(audit, ensure_ascii=False))
audit
