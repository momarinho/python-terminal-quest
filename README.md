# FDE Quest

**Forward-Deployed AI & Production Python Systems**

[![CI](https://github.com/momarinho/python-terminal-quest/actions/workflows/ci.yml/badge.svg)](https://github.com/momarinho/python-terminal-quest/actions/workflows/ci.yml)
![Python 3.13+](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React + Monaco](https://img.shields.io/badge/React%20%2B%20TypeScript-Monaco%20IDE-61DAFB?logo=react&logoColor=black)
![Agentic Hybrid RAG](https://img.shields.io/badge/RAG-Okapi%20BM25%20%2B%20RRF-7C3AED)
[![License: MIT](https://img.shields.io/badge/License-MIT-F5B942.svg)](LICENSE)

An Obsidian 16-bit engineering workspace (backed by the `python-terminal-quest` / `pyquest` runtime) for **Forward-Deployed Engineers (FDEs)** and AI Systems Builders mastering end-to-end production AI delivery—from ML diagnostics, Transformer internals, model routing, and cache-aware context engineering to pre-retrieval ACL RAG, JSON-RPC 2.0 MCP agents, deterministic harnesses, CI evals, OWASP AI security, inference economics, LoRA/DPO, resilient LLM gateways, and real-time full-duplex Voice AI.

**Complete FDE Curriculum:** 14 modules (`module-00` collapsed-by-default *Python Spine* + `module-01..module-13` across 3 FDE Tracks) • 88 interactive stages (`BRIEFING`, `PYTEST_TDD`, `FASTAPI`, `AI_SYSTEMS`, `BUG_HUNT`, `PR_REVIEW`, `TRADE_OFF_QUIZ`, `PERF_BUDGET`, `WRITE_THE_TEST`, `LEGACY_REFACTOR`, and 14 Boss Fights) • 3 Client Pilot Gates (`Multi-Tenant RAG & Context Engineering Pilot`, `Hardened MCP Agent, Deterministic Harness & Eval Suite`, `Production AI Gateway & Real-Time Voice AI Deployment`).

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + TypeScript + Monaco UI"] -->|REST JSON /api/*| API["FastAPI App (src/pyquest/api/app.py)"]
    API --> Loader["CurriculumLoader (YAML + Markdown)"]
    API --> Store["ProgressStore (SQLite WAL)"]
    API --> Grader["PytestGrader (AST Pre-Check + Isolated Subprocess + JUnit XML + Ruff M1+)"]
    API --> Oracle["AgenticRagOracle (BM25 + Vector RRF + AST Inspector + Guardrails)"]
    Loader --> Disk["curriculum/module-* (88 Stages + 3 Pilot Gates)"]
```

### Engineering Highlights & Measured RAG Benchmark
- **Agentic Hybrid RAG Oracle (`src/pyquest/rag/`):** Okapi BM25 + Blake2b dense vectors fused with **Reciprocal Rank Fusion (RRF)**, adaptive query rewriting, zero-spoiler Python `ast` code gap inspection, Second-Brain retrieval across your saved Field Notes, multi-turn token-budgeted history, PII/injection & post-generation spoiler firewalls, transparent reasoning trace, and live `ollama` / `gemini` / `openai_compat` LLM adapters with zero-key `offline-rag` fallback.
- **Isolated `pytest` Grader (`src/pyquest/runner/grader.py`):** Pre-validates Python syntax via `ast.parse` for clickable line/column diagnostics in Monaco, blocks forbidden `conftest.py` / `tests/` path overrides, isolates environment variables, enforces POSIX CPU/file-size `rlimit`s + wall-clock timeouts, parses JUnit XML + `stdout`/`stderr`, and runs `ruff` static diagnostics across `module-01..module-13`.
- **Declarative Assessment Engine (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`):** Server-projected anti-spoiler question payloads (`POST /api/lessons/{id}/assess`) with idempotent XP awards, balanced 4+ option engineering distractors, and option-level explanations.
- **SQLite WAL State & Spaced Review (`src/pyquest/persistence/store.py`):** Persists multi-file code drafts, study notes, flagged stages, daily streaks, 5-tier Hero Companion progression (`[0, 3, 6, 10, 13]` core modules up to *Principal Forward-Deployed AI Engineer*), **Cold Clear vs. Assisted (`needsReview`)** status, Portfolio Guild checklists, and full JSON export/import backups (`GET /api/progress/export`, `POST /api/progress/import`, `POST /api/progress/reset`).
- **Workspace Productivity (`web/src/`):** Split-pane Obsidian Monaco Editor with reference solution diffing, clickable syntax & `ruff` diagnostics, 1-click Battle Log AI diagnosis button, Quick-Action Oracle prompt chips, read-only **`Tests` (`pytest`)** inspector, global `Ctrl+K` command palette, 5-tier Hero Companion 2.0 + Armory + optional AFK mini-game, Boss Gate lock toggle, and Campfire LinkedIn reflection outlines.
- **Interactive Non-Coding Assessment Workspace (`web/src/components/AssessmentWorkspace.tsx`):** Independent desktop scrollable panes with adaptive ratios per mode (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`), integrated `StudyNotesPanel` & `OracleChatPanel` tabs, `PrDiffViewer` with dual line numbers + wrap/width toggles + local line pinning/notes, question progress bar, `localStorage` draft persistence, and retry failure highlighting.
- **Hardened Container & Demo Mode:** Multi-stage non-root `Dockerfile` (`USER pyquest`) and optional read-only `PYQUEST_DEMO_MODE=true` guard disabling arbitrary code execution and state imports for safe public previews.

#### Architectural Trade-offs & Observed `GET /api/oracle/eval` Results
| Decision / Metric | Choice & Outcome |
|---|---|
| **Hybrid Search (Okapi BM25 + Cosine + RRF)** | Preserves exact Python/SQL/AI symbol matching (`TabularEncoder`, `played_ms`, `ROUND_HALF_UP`) alongside semantic vector overlap, eliminating external Elasticsearch/OpenSearch JVM overhead. |
| **Zero-Leak & Firewall Guarantees** | `SolutionLeakError` blocks `solution/` & `tests/` at index time (**`zeroLeakVerified: true`**), pre-flight filters block injections (**`guardrailBlockRate: 1.0`**), and `enforce_output_spoiler_firewall` strips full-solution code dumps. |
| **Offline Retrieval Benchmark (30 queries)** | Measured on the 88-stage `module-00..module-13` corpus (27 retrieval queries across all 14 modules + 3 adversarial guardrails): **`recallAtK: 1.0` (`K=4`)**, **`mrrAtK: 0.9815`**, **`p50LatencyMs: 16.0 ms`**, **`p95LatencyMs: 17.55 ms`**. |
| **Zero-Spoiler AST Inspector** | Compares learner draft AST vs. starter/solution ASTs so even zero-key `offline-rag` mode pinpoints unmodified functions, `SyntaxError`s, and missing constructs without leaking answers. |

---

## Project Roadmap & Feature Checklist

### Completed
- [x] **14-Module, 88-Stage FDE Curriculum (`00-01` .. `13-06`):** Collapsed *Python Spine* (`module-00`, 10 backend survival stages) plus 13 core FDE modules (6 stages each) blending `BRIEFING`, `PYTEST_TDD`, `FASTAPI`, `AI_SYSTEMS`, `BUG_HUNT`, `PR_REVIEW`, `TRADE_OFF_QUIZ`, `PERF_BUDGET`, `WRITE_THE_TEST`, `LEGACY_REFACTOR`, and 14 Boss Fights (`ruff` static diagnostics across `M1..M13`).
- [x] **3 Client Pilot Gates:** End-to-end PRDs, 1-Page FDE Pilot Specs (measured baseline, numeric go-live criteria, Wave-1 slice, rollback & human fallback), sprint checklists, and code review criteria unlocked at core modules `5`, `9`, and `13`.
- [x] **Sandboxed `pytest` Grader & AST/Ruff Diagnostics:** Isolated subprocess runner with POSIX `rlimit`s, forbidden path checks, and Monaco error markers.
- [x] **Obsidian Workspace & Non-Coding Assessment UI:** Multi-file Monaco editor, Solution Diff viewer, Read-Only Test Inspector, Battle Log, Review Queue, Campfire LinkedIn cards, Skill-Tree Roadmap, `Ctrl+K` Quick-Jump Palette, plus adaptive split `AssessmentWorkspace` (`PrDiffViewer`, `StudyNotesPanel`, `OracleChatPanel`).
- [x] **Agentic Engineering Harness (`.agents/`):** Workspace skills (`v2-curriculum-author`, `v2-wave-verifier`, `fde-source-curator`), deterministic `PreToolUse` scope guard (`guard_scope.py`), and programmatic multi-agent workflows (`.agents/workflows/`).
- [x] **Hero Companion 2.0, Armory & AFK Mini-Game:** 5-tier SVG sprites (`[0, 3, 6, 10, 13]` modules, culminating in *Principal Forward-Deployed AI Engineer*) reacting dynamically to typing, runs, and stage mastery, plus optional Boss Gate progression lock.
- [x] **Live Agentic Hybrid RAG Oracle (`src/pyquest/rag/`):** Zero-leak indexer (`SolutionLeakError`), Okapi BM25 + Vector RRF retrieval, Adaptive Query Rewrite, TTL cache, `ast` code inspector, multi-turn memory, Second-Brain Field Notes retrieval, pre/post guardrails, and dual-mode LLM/offline execution.
- [x] **Automated RAG Evaluation Endpoint (`GET /api/oracle/eval`):** Measures `Recall@K`, `MRR@K`, `0%` solution leakage, `100%` guardrail block rate, and `p50`/`p95` latency.
- [x] **Hardened Docker & CI Pipeline:** Non-root multi-stage Dockerfile, read-only `PYQUEST_DEMO_MODE`, and GitHub Actions (`ruff`, `mypy`, `pytest`, `tsc`, Vite build).

### Up Next (Planned Evolutions)
- [ ] **SSE Token Streaming (`POST /api/oracle/stream`):** Stream live LLM tokens word-by-word into the workspace AI Oracle panel.
- [ ] **Optional Neural Embedding Cache (`SQLite`):** Support `nomic-embed-text` (Ollama) and `text-embedding-004` (Gemini) cached locally in SQLite alongside `LocalHashedEmbeddingClient`.
- [ ] **Pyodide (WASM) Pure-Browser Demo Mode:** Run beginner modules directly in-browser via WebAssembly so GitHub Pages / static previews can grade code with zero backend server.
- [ ] **Custom Curriculum Pack Loader:** Allow importing community YAML/Markdown lesson packs for DevOps, Data Engineering, or System Design.

---

## Curriculum Map (13 Core FDE Steps + Optional Python Spine • 88 Stages)

| Module | Track & Topic Focus | Stages | Boss Fight |
|---|---|---|---|
| **00** | *Optional Appendix // Python Spine:* Collapsed backend survival refresher (`Decimal`, `os.replace`, Pydantic v2, `Protocol` fakes, async pool bug hunt, Expand-Contract, FastAPI SSE, `SIGTERM` drain) | 10 | Field Survival Capstone |
| **01** | Track 1 (*FDE Foundations*): AI & ML Essentials for FDEs (stratified splits, `TabularEncoder`, precision/recall threshold tuning, stable softmax & GD) | 6 | Customer Churn Diagnostics Pipeline |
| **02** | Track 1 (*FDE Foundations*): How LLMs Work Under the Hood (BPE subword tokenizer, token budgets, attention, Lost-in-the-Middle, top-k/top-p & streaming bug hunt) | 6 | Mini-LLM Decoding & Logprob Engine |
| **03** | Track 1 (*FDE Foundations*): Model Selection, Routing & Multimodal (SLM/Frontier/LRM/MoE/VLM policy routing, data residency, confidence cascade) | 6 | Enterprise Model Router & Escalation |
| **04** | Track 1 (*FDE Foundations*): Prompt & Context Engineering (prompt chaining, self-consistency, bounded Pydantic repair, compaction, static-prefix caching) | 6 | Cache-Aware Context Extraction Engine |
| **05** | Track 2 (*FDE Core*): RAG & Grounding on Customer Data (sentence chunking, Okapi BM25 + vector RRF, pre-retrieval ACLs, citations, abstention & mini GraphRAG) | 6 | Multi-Tenant Hybrid RAG + GraphRAG |
| **06** | Track 2 (*FDE Core*): AI Agents, Tool Use, MCP & Multi-Agent Orchestration (ReAct/Plan-and-Execute, JSON-RPC 2.0 MCP, Agent Skills, Supervisor DTOs, HITL) | 6 | Governed MCP Multi-Agent Ops Runtime |
| **07** | Track 2 (*FDE Core*): Agentic Harness, Loop & Graph Engineering (alias-safe `Pre/PostToolUse` hooks, `PathPolicy`, `Decimal` loop budgets, cycle detection, isolated verifier) | 6 | Deterministic Harness & Graph Verifier |
| **08** | Track 3 (*FDE Production*): AI Evals, Observability, LLM-as-a-Judge & Drift (`Recall@K`/`MRR@K`, trajectory evals, calibrated judge, `contextvars`, drift gates) | 6 | Production AI Eval & Drift Release Gate |
| **09** | Track 3 (*FDE Production*): AI Safety, Guardrails, Adversarial Security & Governance (PII/zero-width injection, `404` BOLA, `scrypt`, `::ffff:` redirect SSRF, provenance) | 6 | Hardened AI Trust & Security Gateway |
| **10** | Track 3 (*FDE Production*): Latency, Cost, Caching & Production AI Economics (GQA KV-cache VRAM, continuous batching, PagedAttention, speculative decoding) | 6 | Production Inference Capacity Planner |
| **11** | Track 3 (*FDE Production*): Fine-Tuning, LoRA/QLoRA, Distillation & DPO (customization ladder, SFT/DPO leakage/dedup, LoRA/QLoRA VRAM, forgetting gates) | 6 | Fine-Tuning Readiness & DPO Gate |
| **12** | Track 3 (*FDE Production*): AI System Design, Model Serving & Hardware Infra (fallback cascade, `Decimal` ledger, lock-safe Circuit Breaker, idempotency, SSE proxy) | 6 | Resilient Multi-Provider AI Gateway |
| **13** | Track 3 (*FDE Production*): Real-Time Voice AI, Telephony & Full-Duplex Agents (cascaded ASR->LLM->TTS, dynamic endpointing, `played_ms` barge-in, TTFA <=800 ms, AMD/DTMF) | 6 | Real-Time Voice AI Runtime & Caller Evals |

### Client Pilot Gates (`curriculum/projects.yaml`)
1. **Gate #1 (After Module 5):** *Multi-Tenant RAG & Context Engineering Pilot* — 1-Page FDE Pilot Spec + SLM->LRM cascade routing, static-prefix prompt caching, bounded Pydantic repair, pre-retrieval ACL Hybrid RAG + GraphRAG, and verified `[doc_id:idx]` citations.
2. **Gate #2 (After Module 9):** *Hardened MCP Agent, Deterministic Harness & Eval Suite* — 1-Page FDE Pilot Spec + JSON-RPC 2.0 MCP with server-bound `CallerContext`, idempotent HITL, alias-safe `PreToolUse` hooks, `PLAN->ACT->VERIFY` graph runner, CI eval/drift gates, and OWASP LLM/API hardening.
3. **Gate #3 (After Module 13):** *Production AI Gateway & Real-Time Voice AI Deployment* — 1-Page FDE Pilot Spec + serving ADR, GQA KV-cache capacity planner, LoRA/DPO forgetting gate, lock-safe `Decimal` LLM Gateway + SSE proxy, and sub-800 ms full-duplex Voice AI runtime.

---

## Built With Its Own Agent Harness (`.agents/`)

FDE Quest practices deterministic harness engineering on its own codebase under [`.agents/`](.agents/):
- **Modular On-Demand Skills (`.agents/skills/`):** Progressive-disclosure authoring and review playbooks (`v2-curriculum-author`, `v2-wave-verifier`, `fde-source-curator`) loaded only when relevant.
- **Deterministic `PreToolUse` Scope Guard (`.agents/hooks.json` -> `.agents/hooks/guard_scope.py`):** Intercepts `run_command` tool calls before execution to enforce repo boundary rules, block `git push` / `main` mutations, and protect sibling workspaces.
- **Multi-Wave Orchestration (`.agents/workflows/`):** Programmatic Python workflows (`run_v2_waves.py`, `run_fde_enrichment.py`) pairing parallel file-scoped workers with an independent read-only verification pass before commits.

---

## Agentic Hybrid Socratic RAG Oracle (`src/pyquest/rag/`)

Out of the box, the in-app **AI Oracle** (`POST /api/oracle/ask`) runs in **zero-key `offline-rag` mode** with full BM25 + Vector RRF retrieval, `ast` code inspection, Field Notes recall, and Socratic guardrails.

To connect a generative LLM (optional), copy `.env.example` to `.env` and configure `PYQUEST_LLM_PROVIDER`:
```bash
cp .env.example .env
# PYQUEST_LLM_PROVIDER=ollama   # + OLLAMA_BASE_URL=http://127.0.0.1:11434
# PYQUEST_LLM_PROVIDER=gemini   # + GEMINI_API_KEY=AIza...
```

Inspect live RAG benchmark metrics anytime at `GET /api/oracle/eval` or see [`src/pyquest/rag/CAPSTONE_README.md`](src/pyquest/rag/CAPSTONE_README.md).

---

## Quick Start (Local Development)

### 1. Backend (Python + `uv`)
```bash
uv sync --frozen
uv run --frozen pyquest serve --port 8080
```

### 2. Frontend (Vite + React + Monaco)
```bash
cd web
npm install
npm run dev
```

Or build the frontend once and let FastAPI serve the entire app at `http://localhost:8080`:
```bash
cd web && npm run build && cd ..
uv run --frozen pyquest serve --port 8080
```

### Read-Only Demo Mode
To preview the UI safely without executing arbitrary learner code or accepting progress imports:
```bash
PYQUEST_DEMO_MODE=true uv run --frozen pyquest serve --port 8080
```

---

## Verification & Docker
```bash
uv run --frozen ruff check .
uv run --frozen pytest -v
docker run --rm -v "$PWD/web:/app" -w /app node:22-slim sh -c "npx tsc --noEmit && npm run build"
```

```bash
docker compose up --build
```
