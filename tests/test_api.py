from pathlib import Path

from fastapi.testclient import TestClient

from pyquest.api.app import create_app
from pyquest.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        db_path=tmp_path / "progress.db",
        curriculum_dir=REPO_ROOT / "curriculum",
        web_dist_dir=tmp_path / "missing_dist",
    )
    return TestClient(create_app(settings))


def test_health_and_curriculum_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["modules"] == 14
    assert health.json()["lessons"] == 88

    curr = client.get("/api/curriculum")
    assert curr.status_code == 200
    body = curr.json()
    assert body["totalLessons"] == 88
    assert body["completedLessons"] == 0
    assert body["hero"]["tier"] == 1
    assert body["hero"]["title"] == "Apprentice"
    assert len(body["modules"]) == 14
    assert body["modules"][0]["id"] == "module-00"
    assert body["modules"][0]["optional"] is True
    assert body["modules"][0]["track"] == "Optional Appendix"
    assert body["modules"][0]["badge"] == "Python Spine"
    assert body["modules"][0]["insight"]["shareMode"] == "field_notes"
    assert body["modules"][1]["id"] == "module-01"
    assert body["modules"][1]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][5]["id"] == "module-05"
    assert body["modules"][5]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][6]["id"] == "module-06"
    assert body["modules"][6]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][7]["id"] == "module-07"
    assert body["modules"][7]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][10]["id"] == "module-10"
    assert body["modules"][10]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][11]["id"] == "module-11"
    assert body["modules"][11]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][12]["id"] == "module-12"
    assert body["modules"][12]["insight"]["shareMode"] == "linkedin"
    assert body["modules"][13]["id"] == "module-13"
    assert body["modules"][13]["insight"]["shareMode"] == "linkedin"


def test_lesson_run_draft_notes_flag_reset_and_oracle(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Multi-file stage 00-04 (doubles.py, events_schema.py, notifier_service.py, settings.py)
    lesson_resp = client.get("/api/lessons/00-04")
    assert lesson_resp.status_code == 200
    lesson_data = lesson_resp.json()
    assert set(lesson_data["files"].keys()) == {
        "doubles.py",
        "events_schema.py",
        "notifier_service.py",
        "settings.py",
    }
    assert len(lesson_data["testFiles"]) >= 1

    # Save multi-file draft
    draft_files = dict(lesson_data["files"])
    draft_files["settings.py"] = draft_files["settings.py"] + "\n# learner note\n"
    draft_resp = client.post("/api/lessons/00-04/draft", json={"files": draft_files})
    assert draft_resp.status_code == 200
    assert "# learner note" in client.get("/api/lessons/00-04").json()["files"]["settings.py"]

    # Notes & Flag
    notes_resp = client.post("/api/lessons/00-04/notes", json={"notes": "Remember TypeAdapter"})
    assert notes_resp.status_code == 200
    assert notes_resp.json()["notes"] == "Remember TypeAdapter"

    flag_resp = client.post("/api/lessons/00-04/flag", json={"flagged": True})
    assert flag_resp.status_code == 200
    assert flag_resp.json()["flagged"] is True

    # Run with solution passes and updates XP & streak
    sol_files = client.get("/api/lessons/00-04/solution").json()["files"]
    run_resp = client.post("/api/lessons/00-04/run", json={"files": sol_files})
    assert run_resp.status_code == 200
    run_body = run_resp.json()
    assert run_body["result"]["passed"] is True
    assert run_body["progress"]["status"] == "COMPLETED"
    assert run_body["hero"]["earnedXp"] == 125

    # Agentic Hybrid RAG Oracle ask endpoint (offline-rag by default)
    oracle_resp = client.post(
        "/api/oracle/ask",
        json={
            "lessonId": "00-02",
            "question": "Why should I use Decimal and ROUND_HALF_UP instead of float?",
            "files": {},
        },
    )
    assert oracle_resp.status_code == 200
    oracle_body = oracle_resp.json()
    assert oracle_body["mode"] == "offline-rag"
    assert oracle_body["provider"] == "offline-rag"
    assert oracle_body["guardrailTriggered"] is False
    cited_ids = [c["lessonId"] for c in oracle_body["citations"]]
    assert "00-02" in cited_ids or "00-10" in cited_ids

    # Reset restores starter files
    reset_resp = client.post("/api/lessons/00-04/reset")
    assert reset_resp.status_code == 200
    assert "# learner note" not in reset_resp.json()["files"]["settings.py"]


def test_projects_endpoint(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    resp = client.get("/api/projects")
    assert resp.status_code == 200
    data = resp.json()
    assert data["totalProjects"] == 3
    assert [p["id"] for p in data["projects"]] == [
        "proj-01-multi-tenant-rag-context-pilot",
        "proj-02-hardened-mcp-harness-eval-suite",
        "proj-03-production-ai-gateway-voice-deployment",
    ]
    assert [p["requiredModulesCompleted"] for p in data["projects"]] == [5, 9, 13]
    assert [len(p["prerequisiteModuleIds"]) for p in data["projects"]] == [5, 9, 13]
    assert all(not p["milestoneUnlocked"] for p in data["projects"])


def test_solution_reveal_review_reset_and_backup_roundtrip(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    sol_resp = client.get("/api/lessons/00-02/solution")
    assert sol_resp.status_code == 200
    sol_files = sol_resp.json()["files"]

    run_resp = client.post("/api/lessons/00-02/run", json={"files": sol_files})
    assert run_resp.status_code == 200
    prog = run_resp.json()["progress"]
    assert prog["status"] == "COMPLETED"
    assert prog["solutionRevealed"] is True
    assert prog["needsReview"] is True
    assert prog["completedAt"] != ""

    client.post("/api/lessons/00-02/notes", json={"notes": "Backup note check"})
    export_resp = client.get("/api/progress/export")
    assert export_resp.status_code == 200
    backup_payload = export_resp.json()
    assert any(item["lessonId"] == "00-02" for item in backup_payload["lessons"])

    fresh_client = _make_client(tmp_path / "fresh")
    import_resp = fresh_client.post("/api/progress/import", json=backup_payload)
    assert import_resp.status_code == 200
    restored = fresh_client.get("/api/lessons/00-02").json()
    assert restored["progress"]["notes"] == "Backup note check"
    assert restored["progress"]["status"] == "COMPLETED"

    reset_resp = client.post("/api/lessons/00-02/reset")
    assert reset_resp.status_code == 200
    after_reset = client.get("/api/lessons/00-02").json()["progress"]
    assert after_reset["solutionRevealed"] is False
    assert after_reset["hintsRevealed"] == 0

    wipe_resp = client.post("/api/progress/reset")
    assert wipe_resp.status_code == 200
    assert client.get("/api/curriculum").json()["completedLessons"] == 0


def test_demo_mode_blocks_arbitrary_code_execution_and_import(tmp_path: Path) -> None:
    settings = Settings(
        db_path=tmp_path / "demo.db",
        curriculum_dir=REPO_ROOT / "curriculum",
        web_dist_dir=tmp_path / "missing_dist",
        demo_mode=True,
    )
    client = TestClient(create_app(settings))
    assert client.get("/api/health").json()["demoMode"] is True

    run_resp = client.post(
        "/api/lessons/00-02/run",
        json={"files": {"pricing.py": "print('arbitrary')\n"}},
    )
    assert run_resp.status_code == 403

    import_resp = client.post("/api/progress/import", json={"version": "1.0"})
    assert import_resp.status_code == 403


def test_ruff_diagnostics_assessment_and_incident_log_workspace_in_api(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    bug_hunt = client.get("/api/lessons/00-06")
    assert bug_hunt.status_code == 200
    detail = bug_hunt.json()
    assert detail["mode"] == "BUG_HUNT"
    assert detail["prevLessonId"] == "00-05"
    assert detail["nextLessonId"] == "00-07"
    assert "incident.log" in detail["files"]
    assert "client.py" in detail["files"]

    # Module 5+ coding lessons emit structured ruff LintDiagnostic entries
    m5_sol = client.get("/api/lessons/05-02/solution").json()["files"]
    m5_with_unused = {
        fname: (content + "\nimport os\n" if fname.endswith(".py") else content)
        for fname, content in m5_sol.items()
    }
    m5_run = client.post("/api/lessons/05-02/run", json={"files": m5_with_unused})
    assert m5_run.status_code == 200
    m5_result = m5_run.json()["result"]
    assert m5_result["passed"] is True
    assert any(
        d["code"] == "F401" and d["file"].endswith(".py") and d["line"] >= 1 and d["col"] >= 1
        for d in m5_result["lintDiagnostics"]
    )

    # Optional Module 0 skips ruff diagnostics
    m0_sol = client.get("/api/lessons/00-02/solution").json()["files"]
    m0_with_unused = {
        fname: ("import os\n" + content if fname.endswith(".py") else content)
        for fname, content in m0_sol.items()
    }
    m0_run = client.post("/api/lessons/00-02/run", json={"files": m0_with_unused})
    assert m0_run.status_code == 200
    assert m0_run.json()["result"]["lintDiagnostics"] == []

    # Interactive BRIEFING stage (05-01) grades via /assess and awards XP idempotently
    briefing = client.get("/api/lessons/05-01").json()
    assert briefing["mode"] == "BRIEFING"
    assess_ok = client.post(
        "/api/lessons/05-01/assess",
        json={
            "answers": {
                "q-post-acl-leak": ["starvation-and-idf-leak"],
                "q-retrieval-paradigms": ["colbert-and-vectorless", "graphrag-and-agentic"],
                "q-hybrid-rrf-hnsw": ["scale-invariance", "exact-and-semantic"],
            }
        },
    )
    assert assess_ok.status_code == 200
    assert assess_ok.json()["passed"] is True
    assert assess_ok.json()["xpAwarded"] == 50

    # Submitting /assess on a coding stage rejects cleanly with 400
    bad_assess = client.post("/api/lessons/00-02/assess", json={"answers": {}})
    assert bad_assess.status_code == 400
