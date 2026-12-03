"""Programmatic Antigravity workflow for orchestrating V2 Waves 3, 4, and 5."""

import json

PLAN_PATH = "docs/V2_MASTER_PLAN.yaml"

WAVE_PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "wave": {"type": "string"},
        "modules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "moduleId": {"type": "string"},
                    "dir": {"type": "string"},
                    "legacyDir": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["moduleId", "dir", "summary"],
            },
        },
        "notes": {"type": "string"},
    },
    "required": ["wave", "modules", "notes"],
}

WORKER_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "moduleId": {"type": "string"},
        "dir": {"type": "string"},
        "stageIds": {"type": "array", "items": {"type": "string"}},
        "checksPassed": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["moduleId", "dir", "stageIds", "checksPassed", "summary"],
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
        "allTestsPassed": {"type": "boolean"},
        "findings": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["totalModules", "totalStages", "allTestsPassed", "findings", "summary"],
}


async def run_curriculum_wave(wave_name: str, prior_summary: str) -> dict:
    """Execute Prep -> Parallel Module Workers -> Integrate & Verify for one wave."""
    phase(f"{wave_name}: Prep")
    prep = await agent(
        prompt=(
            f"Read {PLAN_PATH} for `{wave_name}`.\n"
            f"Context from previous phase: {prior_summary}\n"
            "Do ONLY sequential shared prep needed before module workers run "
            "(for wave-4, if curriculum/module-07-llm-rag-engineering exists and needs "
            "renaming to module-07-llm-structured-io, handle the directory migration cleanly now). "
            "Do NOT author individual module stages here; return the module list for parallel workers."
        ),
        schema=WAVE_PLAN_SCHEMA,
        role=f"{wave_name} Prep Supervisor",
    )
    log(f"{wave_name} prep planned {len(prep['modules'])} modules")

    phase(f"{wave_name}: Parallel Module Authors")
    worker_results = await parallel(
        prep["modules"],
        lambda mod: agent(
            prompt=(
                "Read and follow .agents/skills/v2-curriculum-author/SKILL.md and "
                f"the `{mod['moduleId']}` specification inside {PLAN_PATH}.\n"
                f"STRICT FILE BOUNDARY: Write ONLY inside `{mod['dir']}/`.\n"
                "Do NOT edit curriculum/modules-meta.yaml, curriculum/projects.yaml, src/, web/, or tests/.\n"
                f"Task summary: {mod['summary']}\n"
                "Ensure exactly 7 stages (XX-01..XX-07), starter fails cleanly, solution passes pytest "
                "and ruff (E,F,B,UP ignoring E501), concept.md >= 400 chars with zero spoilers, "
                "hints.yaml has 3 distinct hints, and zero # TODO in BUG_HUNT/LEGACY_REFACTOR."
            ),
            schema=WORKER_RESULT_SCHEMA,
            workspace="inherit",
            role=f"Author {mod['moduleId']}",
        ),
    )
    log(f"{wave_name} workers finished: {json.dumps(worker_results, ensure_ascii=False)}")

    phase(f"{wave_name}: Integrate, Verify & Commit")
    verified = await agent(
        prompt=(
            f"Integrate `{wave_name}` after module workers finished:\n"
            f"{json.dumps(worker_results, indent=2, ensure_ascii=False)}\n\n"
            f"Read {PLAN_PATH} (`{wave_name}.sharedFilesAfterWorkers` if present) and follow "
            ".agents/skills/v2-wave-verifier/SKILL.md.\n"
            "Update shared metadata/tests needed for this wave so `uv run ruff check .` and "
            "`uv run pytest -v` pass 100%. Fix any module defects found.\n"
            f"Once green on branch v2-ai-agentic-platform (leaving main untouched), create one atomic git commit "
            f"for {wave_name} (exclude unrelated untracked files like docs/CURRICULUM_AUDIT.md if not part of the wave)."
        ),
        schema=WAVE_VERIFY_SCHEMA,
        role=f"{wave_name} Verifier",
    )
    if not verified["passed"]:
        raise RuntimeError(f"{wave_name} verification failed: {verified['summary']}")
    return verified


# --- Main Orchestration Pipeline ---
w3 = await run_curriculum_wave(
    "wave-3",
    "Wave 2 (a7bf32c) completed M0..M2 (7 stages each). M3..M6 still have legacy stage sets.",
)
log("Wave 3 committed:", w3["commitSha"])

w4 = await run_curriculum_wave(
    "wave-4",
    f"Wave 3 completed ({w3['commitSha']}): {w3['summary']}",
)
log("Wave 4 committed:", w4["commitSha"])

phase("wave-5: Global Sync, Frontend Build & Final Audit")
w5 = await agent(
    prompt=(
        f"Execute `wave-5` from {PLAN_PATH}.\n"
        f"Prior waves: wave-3={w3['commitSha']}, wave-4={w4['commitSha']}.\n"
        "1. Sync curriculum/modules-meta.yaml (11 modules), curriculum/projects.yaml (gates [4, 6, 10]), "
        "src/pyquest/persistence/store.py, web/src/components/HeroCompanion.tsx, web/src/pages/RoadmapPage.tsx, "
        "src/pyquest/rag/evaluator.py, src/pyquest/rag/pipeline.py, tests/, and README.md.\n"
        "2. Follow .agents/skills/v2-wave-verifier/SKILL.md: run ruff, full pytest -v, and Docker node:22-alpine "
        "frontend build (npx tsc --noEmit && npm run build).\n"
        "3. Commit Wave 5 cleanly on v2-ai-agentic-platform."
    ),
    schema=WAVE_VERIFY_SCHEMA,
    role="Wave 5 Global Integrator",
)
if not w5["passed"]:
    raise RuntimeError(f"wave-5 failed: {w5['summary']}")

phase("Final Independent Review")
audit = await agent(
    prompt=(
        f"Perform a read-only final audit against {PLAN_PATH} and .agents/skills/v2-wave-verifier/SKILL.md.\n"
        "Verify 11 modules, 77 stages, 3 portfolio gates, ruff check ., and pytest -v. "
        "Check for any spoilers in concept.md, hidden test contracts, or # TODO in BUG_HUNT/LEGACY_REFACTOR. "
        "Do NOT edit files; report objective findings."
    ),
    schema=FINAL_AUDIT_SCHEMA,
    role="Final Independent Auditor",
)
log("Final Audit:", json.dumps(audit, ensure_ascii=False))
audit
