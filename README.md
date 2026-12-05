# FDE Quest

**Forward-Deployed AI & Production Python Systems**

[![CI](https://github.com/momarinho/python-terminal-quest/actions/workflows/ci.yml/badge.svg)](https://github.com/momarinho/python-terminal-quest/actions/workflows/ci.yml)
![Python 3.13+](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React + Monaco](https://img.shields.io/badge/React%20%2B%20TypeScript-Monaco%20IDE-61DAFB?logo=react&logoColor=black)
![Agentic Hybrid RAG](https://img.shields.io/badge/RAG-Okapi%20BM25%20%2B%20RRF-7C3AED)
[![License: MIT](https://img.shields.io/badge/License-MIT-F5B942.svg)](LICENSE)

An Obsidian 16-bit engineering workspace (backed by the `python-terminal-quest` / `pyquest` runtime) for Forward-Deployed Engineers and Backend Builders mastering **Python 3.13**, **Surviving Legacy & Runtime Systems**, **Production Data, APIs, Resilience & AppSec**, and **Applied AI, MCP & Agentic Delivery** (`LLM Structured I/O`, `Multi-Tenant RAG`, `MCP Tool Security`, and `Agent Orchestration, HITL & CI Evals`).

**Complete Curriculum (v2):** 11 modules (`module-00` collapsed-by-default *Appendix // Python 3.13 Essentials* + `module-01..module-10` across 3 Field-Delivery Tracks) • 77 interactive stages (`BRIEFING`, `PYTEST_TDD`, `FASTAPI`, `AI_SYSTEMS`, `BUG_HUNT`, `PR_REVIEW`, `TRADE_OFF_QUIZ`, `PERF_BUDGET`, `WRITE_THE_TEST`, `LEGACY_REFACTOR`, and 11 Boss Fights) • 3 Client Pilot Gates (`Production Data & Streaming API`, `Hardened Multi-Tenant Event Gateway`, `Governed Agentic AI & MCP Platform`).

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + TypeScript + Monaco UI"] -->|REST JSON /api/*| API["FastAPI App (src/pyquest/api/app.py)"]
    API --> Loader["CurriculumLoader (YAML + Markdown)"]
    API --> Store["ProgressStore (SQLite WAL)"]
    API --> Grader["PytestGrader (AST Pre-Check + Isolated Subprocess + JUnit XML + Ruff M1+)"]
    API --> Oracle["AgenticRagOracle (BM25 + Vector RRF + AST Inspector + Guardrails)"]
    Loader --> Disk["curriculum/module-* (77 Stages + 3 Guild PRDs)"]
```

### Engineering Highlights & Measured RAG Benchmark
- **Agentic Hybrid RAG Oracle (`src/pyquest/rag/`):** Okapi BM25 + Blake2b dense vectors fused with **Reciprocal Rank Fusion (RRF)**, adaptive query rewriting, zero-spoiler Python `ast` code gap inspection, Second-Brain retrieval across your saved Field Notes, multi-turn token-budgeted history, PII/injection & post-generation spoiler firewalls, transparent reasoning trace, and live `ollama` / `gemini` / `openai_compat` LLM adapters with zero-key `offline-rag` fallback.
- **Isolated `pytest` Grader (`src/pyquest/runner/grader.py`):** Pre-validates Python syntax via `ast.parse` for clickable line/column diagnostics in Monaco, blocks forbidden `conftest.py` / `tests/` path overrides, isolates environment variables, enforces POSIX CPU/file-size `rlimit`s + wall-clock timeouts, parses JUnit XML + `stdout`/`stderr`, and runs `ruff` static diagnostics across `module-01..module-10`.
- **Declarative Assessment Engine (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`):** Server-projected anti-spoiler question payloads (`POST /api/lessons/{id}/assess`) with idempotent XP awards, balanced 4+ option engineering distractors, and option-level explanations.
- **SQLite WAL State & Spaced Review (`src/pyquest/persistence/store.py`):** Persists multi-file code drafts, study notes, flagged stages, daily streaks, 5-tier Hero Companion progression (`[0, 2, 4, 6, 10]` core modules), **Cold Clear vs. Assisted (`needsReview`)** status, Portfolio Guild checklists, and full JSON export/import backups (`GET /api/progress/export`, `POST /api/progress/import`, `POST /api/progress/reset`).
- **Workspace Productivity (`web/src/`):** Split-pane Obsidian Monaco Editor with reference solution diffing, clickable syntax & `ruff` diagnostics, 1-click Battle Log AI diagnosis button, Quick-Action Oracle prompt chips, read-only **`Tests` (`pytest`)** inspector, global `Ctrl+K` command palette, 5-tier Hero Companion 2.0 + Armory + optional AFK mini-game, Boss Gate lock toggle, and Campfire LinkedIn reflection outlines.
- **Interactive Non-Coding Assessment Workspace (`web/src/components/AssessmentWorkspace.tsx`):** Independent desktop scrollable panes with adaptive ratios per mode (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`), integrated `StudyNotesPanel` & `OracleChatPanel` tabs, `PrDiffViewer` with dual line numbers + wrap/width toggles + local line pinning/notes, question progress bar, `localStorage` draft persistence, and retry failure highlighting.
- **Hardened Container & Demo Mode:** Multi-stage non-root `Dockerfile` (`USER pyquest`) and optional read-only `PYQUEST_DEMO_MODE=true` guard disabling arbitrary code execution and state imports for safe public previews.

#### Architectural Trade-offs & Observed `GET /api/oracle/eval` Results
| Decision / Metric | Choice & Outcome |
|---|---|
| **Hybrid Search (Okapi BM25 + Cosine + RRF)** | Preserves exact Python/SQL symbol matching (`selectinload`, `ROUND_HALF_UP`) alongside semantic vector overlap, eliminating external Elasticsearch/OpenSearch JVM overhead. |
| **Zero-Leak & Firewall Guarantees** | `SolutionLeakError` blocks `solution/` & `tests/` at index time (**`zeroLeakVerified: true`**), pre-flight filters block injections (**`guardrailBlockRate: 1.0`**), and `enforce_output_spoiler_firewall` strips full-solution code dumps. |
| **Offline Retrieval Benchmark (22 queries)** | Measured on the FDE-enriched 77-stage `module-00..module-10` corpus (19 retrieval queries + 3 adversarial guardrails): **`recallAtK: 1.0` (`K=4`)**, **`mrrAtK: 1.0`**, **`p50LatencyMs: 16.0 ms`**, **`p95LatencyMs: 17.0 ms`**. |
| **Zero-Spoiler AST Inspector** | Compares learner draft AST vs. starter/solution ASTs so even zero-key `offline-rag` mode pinpoints unmodified functions, `SyntaxError`s, and missing constructs without leaking answers. |

---

## Project Roadmap & Feature Checklist

### Completed
- [x] **11-Module, 77-Stage v2 Curriculum (`00-01` .. `10-07`):** Collapsed *Appendix // Python 3.13 Essentials* (`module-00`) plus 10 core field-delivery modules (7 stages each) blending `BRIEFING`, `PYTEST_TDD`, `FASTAPI`, `AI_SYSTEMS`, `BUG_HUNT`, `PR_REVIEW`, `TRADE_OFF_QUIZ`, `PERF_BUDGET`, `WRITE_THE_TEST`, `LEGACY_REFACTOR`, and 11 Boss Fights (`ruff` static diagnostics across `M1..M10`), audited via Blind Student simulations ([`docs/PEDAGOGICAL_AUDIT_V2.md`](docs/PEDAGOGICAL_AUDIT_V2.md)) and enriched in Track 3 (`M7–M10`) with Forward Deployed Engineer (FDE) framing and verified primary reading links ([`docs/fde-notes/`](docs/fde-notes/)).
- [x] **3 Client Pilot Gates:** End-to-end PRDs, 1-Page Pilot Specs (measured baseline, numeric go-live criteria, Wave-1 slice, rollback & human fallback), sprint checklists, code review criteria, and AWS mapping unlocked at modules `4`, `6`, and `10`.
- [x] **Sandboxed `pytest` Grader & AST/Ruff Diagnostics:** Isolated subprocess runner with POSIX `rlimit`s, forbidden path checks, and Monaco error markers.
- [x] **Obsidian Workspace & Non-Coding Assessment UI:** Multi-file Monaco editor, Solution Diff viewer, Read-Only Test Inspector, Battle Log, Review Queue, Campfire LinkedIn cards, Skill-Tree Roadmap, `Ctrl+K` Quick-Jump Palette, plus adaptive split `AssessmentWorkspace` (`PrDiffViewer`, `StudyNotesPanel`, `OracleChatPanel`).
- [x] **Agentic Engineering Harness (`.agents/`):** Workspace skills (`v2-curriculum-author`, `v2-wave-verifier`, `fde-source-curator`), deterministic `PreToolUse` scope guard (`guard_scope.py`), and programmatic multi-agent workflows (`.agents/workflows/`).
- [x] **Hero Companion 2.0, Armory & AFK Mini-Game:** 5-tier SVG sprites (`[0, 2, 4, 6, 10]` modules) reacting dynamically to typing, runs, and stage mastery, plus optional Boss Gate progression lock.
- [x] **Live Agentic Hybrid RAG Oracle (`src/pyquest/rag/`):** Zero-leak indexer (`SolutionLeakError`), Okapi BM25 + Vector RRF retrieval, Adaptive Query Rewrite, TTL cache, `ast` code inspector, multi-turn memory, Second-Brain Field Notes retrieval, pre/post guardrails, and dual-mode LLM/offline execution.
- [x] **Automated RAG Evaluation Endpoint (`GET /api/oracle/eval`):** Measures `Recall@K`, `MRR@K`, `0%` solution leakage, `100%` guardrail block rate, and `p50`/`p95` latency.
- [x] **Hardened Docker & CI Pipeline:** Non-root multi-stage Dockerfile, read-only `PYQUEST_DEMO_MODE`, and GitHub Actions (`ruff`, `mypy`, `pytest`, `tsc`, Vite build).

### Up Next (Planned Evolutions)
- [ ] **SSE Token Streaming (`POST /api/oracle/stream`):** Stream live LLM tokens word-by-word into the workspace AI Oracle panel.
- [ ] **Optional Neural Embedding Cache (`SQLite`):** Support `nomic-embed-text` (Ollama) and `text-embedding-004` (Gemini) cached locally in SQLite alongside `LocalHashedEmbeddingClient`.
- [ ] **Pyodide (WASM) Pure-Browser Demo Mode:** Run beginner modules directly in-browser via WebAssembly so GitHub Pages / static previews can grade code with zero backend server.
- [ ] **Custom Curriculum Pack Loader:** Allow importing community YAML/Markdown lesson packs for DevOps, Data Engineering, or System Design.

---

## Curriculum Map (11 Modules • 77 Stages)

| Module | Topic Focus | Stages | Boss Fight |
|---|---|---|---|
| **00** | *Appendix // Python 3.13 Essentials:* Collapsed syntax refresher (`Decimal`, `match/case`, `Protocol`, `os.replace`, Footgun PR) | 7 | Fast-Track Atomic Decimal Ledger |
| **01** | Track 1 (*Surviving Legacy & Runtime Systems*): Architecture, Typing & `pytest` (Ports & Adapters, Pydantic v2, `Protocol` Fakes, Legacy Refactor) | 7 | Multi-Module Billing Core |
| **02** | Track 1 (*Surviving Legacy & Runtime Systems*): Concurrency & Runtime Discipline (GIL, pools, `tracemalloc`, `TaskGroup`, `httpx`, Async Pool Bug Hunt) | 7 | Resilient Async Health Aggregator |
| **03** | Track 2 (*Production Data, APIs, Resilience & AppSec*): PostgreSQL, SQLAlchemy 2.0 & Zero-Downtime Ops (`EXPLAIN`, keyset, `selectinload`, Expand-Contract) | 7 | Zero-N+1 Order & Reservation Repo |
| **04** | Track 2 (*Production Data, APIs, Resilience & AppSec*): Production FastAPI & Real-Time SSE (RFC 9457, PyJWT RBAC, `contextvars`, Cache/Rate Limit, SSE, Regression Suite) | 7 | Hardened Admin Gateway + Audit SSE |
| **05** | Track 2 (*Production Data, APIs, Resilience & AppSec*): Distributed Resilience (Idempotency SHA-256, Circuit Breaker, Outbox, DLQ, HMAC, `SIGTERM` Drain) | 7 | Resilient Event Relay Engine |
| **06** | Track 2 (*Production Data, APIs, Resilience & AppSec*): Defensive AppSec & OWASP API Security (`scrypt`, BOLA/BOPLA, SSRF redirect/IPv6, PR #418 Security Audit) | 7 | Hardened Webhook & Artifact Vault API |
| **07** | Track 3 (*Applied AI, MCP & Agentic Delivery*): LLM Engineering & Structured I/O (`Decimal` budgets, PII scrubbing, Pydantic v2 repair loop, provider fallback, SSE) | 7 | Resilient Structured LLM Gateway |
| **08** | Track 3 (*Applied AI, MCP & Agentic Delivery*): Production Multi-Tenant RAG (Sentence chunking, BM25 + vector RRF, pre-retrieval ACL, citation verification) | 7 | Multi-Tenant Grounded RAG Engine |
| **09** | Track 3 (*Applied AI, MCP & Agentic Delivery*): MCP & Tool Security (JSON-RPC 2.0 server/client, strict Pydantic schemas, SSRF/path/injection guards) | 7 | Hardened Offline MCP Server Runtime |
| **10** | Track 3 (*Applied AI, MCP & Agentic Delivery*): Agent Orchestration, HITL & CI Evals (`PLAN->ACT->VERIFY`, Supervisor->Workers, SQLite HITL, CI eval gates) | 7 | Governed Multi-Agent Triage Orchestrator |

### Client Pilot Gates (`curriculum/projects.yaml`)
1. **Gate #1 (After Module 4):** *Production Data & Streaming API* — 1-Page Pilot Spec + PostgreSQL 16, SQLAlchemy 2.0 zero-N+1, optimistic locking, Alembic, FastAPI RFC 9457, PyJWT RBAC, SSE audit stream.
2. **Gate #2 (After Module 6):** *Hardened Multi-Tenant Event Gateway* — 1-Page Pilot Spec + Idempotency SHA-256, Outbox, Circuit Breaker, `SIGTERM` drain, `scrypt` timing parity, BOLA `404`, redirect/IPv6 SSRF guard, symlink vault.
3. **Gate #3 (After Module 10):** *Governed Agentic AI & MCP Platform* — 1-Page Pilot Spec + LLM `Decimal` budgets + repair loop, pre-retrieval ACL RAG, hardened JSON-RPC 2.0 MCP runtime, `Supervisor -> Workers`, SQLite HITL checkpoints, offline CI evals & AWS mapping.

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
