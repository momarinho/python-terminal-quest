---
name: v2-curriculum-author
description: >-
  Use when creating or upgrading v2 curriculum modules, stages, starter code,
  reference solutions, tests, hints, or assessments in curriculum/.
---

# V2 Curriculum Authoring Contract

Follow these non-negotiable standards whenever creating or upgrading stages in
`curriculum/module-XX-*`:

## 1. Directory & Stage Files

* **Coding stage (`PYTEST_TDD`, `FASTAPI`, `AI_SYSTEMS`, `BUG_HUNT`, `LEGACY_REFACTOR`, `WRITE_THE_TEST`, `PERF_BUDGET`, or `kind: BOSS`):**
  * `lesson.yaml` (`id`, `moduleId`, `moduleTitle`, `title`, `objective`, `mode`, `kind`, `xp`, `tags`, `entryFile`)
  * `concept.md` (at least 400 non-whitespace characters)
  * `hints.yaml` (`hints:` list with **exactly 3 distinct non-blank progressive hints**)
  * `starter/<entryFile>` (plus any extra starter files or `incident.log` / `pr_notes.md` as required)
  * `solution/<entryFile>` (matching `starter/` file set cleanly)
  * `tests/test_*.py`
* **Assessment stage (`BRIEFING`, `TRADE_OFF_QUIZ`, `PR_REVIEW`):**
  * `lesson.yaml` with `assessment:` (`scenario`, optional `diffFilename` + `codeDiff` for `PR_REVIEW`, and `questions:` where each option has `id`, `label`, `is_correct`, `explanation`)
  * `concept.md` (at least 400 non-whitespace characters)
  * No `starter/`, `solution/`, or `tests/` directories required.

## 2. Quality & Anti-Spoiler Rules

1. **Use FDE reference notes when available (`M7–M10`):** If `docs/fde-notes/<moduleId>.md` exists, read it first, weave its FDE customer-value framing, production failure modes, and trade-offs into `concept.md` and `assessment` questions, and include a concise `## Recommended FDE Reading` section at the end of `concept.md` using **only verified links** from that notes file (never invent URLs).
2. **Zero hidden test contracts:** Every expected function/class name, signature, key, error type, HTTP status code, and edge-case rule asserted in `tests/` MUST be documented explicitly in `concept.md` and/or `starter/`.
3. **Zero spoilers in `concept.md` & `hints.yaml`:** Explain the engineering principles, invariants, and contracts—never paste the full solution implementation.
4. **Zero `# TODO` stubs in `BUG_HUNT` and `LEGACY_REFACTOR`:** Starter code in these modes must look like complete, realistic production code with realistic bugs or legacy coupling (plus `incident.log` / `pr_notes.md` where specified).
5. **100% offline & deterministic tests:** Never call external networks, live LLMs, or real remote databases in stage `tests/`. Use `httpx.MockTransport`, in-memory SQLite, `Protocol` Fakes, injectable clocks/resolvers, and FastAPI `TestClient`.
6. **Starter fails cleanly, solution passes with zero lint errors:**
   * `starter/` MUST fail `pytest` at `EXECUTION` or `TEST` stage (never `SYNTAX`).
   * `solution/` MUST pass `pytest` AND `ruff check --select E,F,B,UP --ignore E501` for `module-01` through `module-10`.

## 3. Verification Before Finishing a Module

Run targeted validation for the module you authored/edited before reporting completion:

```bash
uv run ruff check curriculum/module-XX-*
uv run pytest tests/test_curriculum_smoke.py -k "<module_prefix_or_lesson_ids>" -v
```
