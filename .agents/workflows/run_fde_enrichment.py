"""Programmatic Antigravity workflow for curating FDE notes and enriching Track 3 (M7..M10)."""

import json

PLAN_PATH = "docs/V2_MASTER_PLAN.yaml"

TRACK3_MODULES = [
    {"moduleId": "module-07", "dir": "curriculum/module-07-llm-structured-io"},
    {"moduleId": "module-08", "dir": "curriculum/module-08-multitenant-rag"},
    {"moduleId": "module-09", "dir": "curriculum/module-09-mcp-tool-security"},
    {"moduleId": "module-10", "dir": "curriculum/module-10-agent-orchestration-evals"},
]

CURATION_SCHEMA = {
    "type": "object",
    "properties": {
        "moduleId": {"type": "string"},
        "notesPath": {"type": "string"},
        "verifiedUrls": {"type": "integer"},
        "unavailableUrls": {"type": "integer"},
        "summary": {"type": "string"},
    },
    "required": ["moduleId", "notesPath", "verifiedUrls", "unavailableUrls", "summary"],
}

ENRICH_SCHEMA = {
    "type": "object",
    "properties": {
        "moduleId": {"type": "string"},
        "dir": {"type": "string"},
        "updatedFiles": {"type": "array", "items": {"type": "string"}},
        "checksPassed": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["moduleId", "dir", "updatedFiles", "checksPassed", "summary"],
}

VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "passed": {"type": "boolean"},
        "branch": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["passed", "branch", "summary"],
}


phase("Phase 1: Curate FDE Reference Notes (Parallel)")
curation_results = await parallel(
    TRACK3_MODULES,
    lambda mod: agent(
        prompt=(
            "Read and follow .agents/skills/fde-source-curator/SKILL.md.\n"
            f"Read `waves.wave-6-fde-enrichment.curatedFdeSources.{mod['moduleId']}` in {PLAN_PATH}.\n"
            "Fetch and summarize ONLY the curated URLs listed for that module using search_web or public HTTP GET.\n"
            f"STRICT FILE BOUNDARY: Write ONLY to `docs/fde-notes/{mod['moduleId']}.md`.\n"
            "Skip any blocked/unavailable URL immediately without attempting bypasses."
        ),
        schema=CURATION_SCHEMA,
        workspace="inherit",
        role=f"Curate FDE {mod['moduleId']}",
    ),
)
log("Curation finished:", json.dumps(curation_results, ensure_ascii=False))

phase("Phase 2: Enrich Track 3 Modules M7..M10 (Parallel)")
enrichment_results = await parallel(
    TRACK3_MODULES,
    lambda mod: agent(
        prompt=(
            "Read and follow .agents/skills/v2-curriculum-author/SKILL.md and "
            f"`docs/fde-notes/{mod['moduleId']}.md`.\n"
            f"STRICT FILE BOUNDARY: Edit ONLY inside `{mod['dir']}/`.\n"
            "Enrich `concept.md` across the 7 stages with FDE production framing, failure modes, "
            "and a concise `## Recommended FDE Reading` section using ONLY verified links from "
            f"`docs/fde-notes/{mod['moduleId']}.md`. Where helpful, refine BRIEFING/PR_REVIEW/TRADE_OFF_QUIZ "
            "explanations without breaking existing stage IDs, coding contracts, starter/solution behavior, or tests.\n"
            f"Run targeted pytest (`uv run --frozen pytest tests/test_curriculum_smoke.py -k '{mod['moduleId'][-2:]}-' -v`) "
            "before finishing."
        ),
        schema=ENRICH_SCHEMA,
        workspace="inherit",
        role=f"Enrich {mod['moduleId']}",
    ),
)
log("Enrichment finished:", json.dumps(enrichment_results, ensure_ascii=False))

phase("Phase 3: Full Verification")
verification = await agent(
    prompt=(
        "Follow .agents/skills/v2-wave-verifier/SKILL.md (use `--frozen` with `uv run` or `.venv/bin/` "
        "so uv.lock stays untouched).\n"
        "Verify `ruff check .`, full `pytest -v`, and confirm `test_oracle_rag.py` still passes with all "
        "FDE-enriched `concept.md` files. Do NOT commit to `main`; summarize branch state and verification output."
    ),
    schema=VERIFY_SCHEMA,
    role="FDE Enrichment Verifier",
)
if not verification["passed"]:
    raise RuntimeError(f"Verification failed: {verification['summary']}")
verification
