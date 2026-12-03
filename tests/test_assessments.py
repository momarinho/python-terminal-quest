from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pyquest.api.app import create_app
from pyquest.config import Settings
from pyquest.curriculum.loader import CurriculumLoader
from pyquest.rag.code_inspector import inspect_learner_code_gaps


def _write_assessment_curriculum(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    meta_yaml = """modules:
  - moduleId: "module-00"
    order: 0
    phase: 1
    title: "Module 0: Python Syntax Fast-Track"
    subtitle: "Optional syntax refresher"
    track: "fast-track"
    optional: true
    shareMode: "field_notes"
    linkedinAngle:
      hook: "Internal refresher hook"
      pythonInsight: "Internal refresher insight"
      codeComparison: "x = 1"
    reflectionPrompts:
      - "Review core Python types."
  - moduleId: "module-01"
    order: 1
    phase: 1
    title: "Module 1: Systems Decisions & Reviews"
    subtitle: "Briefing, Trade-Offs & PR Reviews"
    shareMode: "linkedin"
    linkedinAngle:
      hook: "Architecture hook"
      pythonInsight: "Trade-off judgment beats syntax memorization."
      codeComparison: "def f(): pass"
    reflectionPrompts:
      - "What invariant broke in PR #42?"
"""
    (root / "modules-meta.yaml").write_text(meta_yaml, encoding="utf-8")

    # Module 0: BRIEFING lesson (no starter/solution/tests dirs)
    m0 = root / "module-00-fast-track" / "00-01-briefing"
    m0.mkdir(parents=True)
    (m0 / "concept.md").write_text(
        "## Platform Briefing\n\n"
        "Review how isolated pytest grading, typing, and zero-float Decimal choices fit together across the curriculum.\n"
        * 5,
        encoding="utf-8",
    )
    (m0 / "lesson.yaml").write_text(
        """id: "00-01"
moduleId: "module-00"
moduleTitle: "Module 0: Python Syntax Fast-Track"
title: "Architecture Briefing"
objective: "Verify system mental model before writing backend code."
mode: BRIEFING
xp: 75
assessment:
  scenario: "Your team is bootstrapping a new ledger service."
  questions:
    - id: "q1"
      prompt: "Which numeric representation prevents binary rounding drift in money math?"
      multi_select: false
      options:
        - id: "a"
          label: "Python float with round(..., 2)"
          is_correct: false
          explanation: "IEEE-754 floats lose exact base-10 representation (0.1 + 0.2 != 0.3)."
        - id: "b"
          label: "Decimal parsed from strings with ROUND_HALF_UP"
          is_correct: true
          explanation: "Decimal preserves exact base-10 arithmetic for financial amounts."
""",
        encoding="utf-8",
    )

    # Module 1: TRADE_OFF_QUIZ + PR_REVIEW lessons
    m1_quiz = root / "module-01-decisions" / "01-01-trade-off-quiz"
    m1_quiz.mkdir(parents=True)
    (m1_quiz / "concept.md").write_text(
        "## Trade-Off Evaluation\n\nCompare queue reliability guarantees and retry pitfalls.\n" * 6,
        encoding="utf-8",
    )
    (m1_quiz / "lesson.yaml").write_text(
        """id: "01-01"
moduleId: "module-01"
moduleTitle: "Module 1: Systems Decisions & Reviews"
title: "Queue Reliability Trade-Offs"
objective: "Select all failure modes prevented by a Transactional Outbox."
mode: TRADE_OFF_QUIZ
xp: 120
assessment:
  scenario: "Payment checkout writes Postgres rows and publishes an async Kafka event."
  questions:
    - id: "q-outbox"
      prompt: "Which two invariants does the Transactional Outbox solve?"
      multi_select: true
      options:
        - id: "dual-write"
          label: "Eliminates DB-commit succeeded / broker-publish crashed split-brain"
          is_correct: true
          explanation: "Writing the event in the same ACID transaction prevents dual-write loss."
        - id: "rollback-safety"
          label: "Prevents publishing ghost events for rolled-back transactions"
          is_correct: true
          explanation: "If the DB transaction rolls back, the outbox row is never committed."
        - id: "zero-latency"
          label: "Eliminates network serialization overhead across services"
          is_correct: false
          explanation: "An outbox ensures consistency, not lower serialization cost."
""",
        encoding="utf-8",
    )

    m1_pr = root / "module-01-decisions" / "01-02-pr-review"
    m1_pr.mkdir(parents=True)
    (m1_pr / "concept.md").write_text(
        "## PR Review: Outbound Webhook Preview\n\nAudit the diff for SSRF and BOLA regressions.\n" * 6,
        encoding="utf-8",
    )
    (m1_pr / "lesson.yaml").write_text(
        """id: "01-02"
moduleId: "module-01"
moduleTitle: "Module 1: Systems Decisions & Reviews"
title: "PR #88 Security Audit"
objective: "Spot all security defects introduced in this FastAPI diff."
mode: PR_REVIEW
xp: 150
assessment:
  scenario: "Junior PR claims functional smoke tests are green."
  diffFilename: "webhook_router.py"
  codeDiff: |
    @@ -12,4 +12,6 @@
    -if record.tenant_id != current_tenant:
    -    raise HTTPException(status_code=404)
    +ip = ipaddress.ip_address(resolved_ip)
    +if ip.is_private:
    +    raise HTTPException(status_code=400)
     return fetch(url)
  questions:
    - id: "q-sec"
      prompt: "Which vulnerabilities are present in the PR diff?"
      multi_select: true
      options:
        - id: "bola"
          label: "Removed tenant check re-introduces BOLA (OWASP API1)"
          is_correct: true
          explanation: "Removing tenant ownership validation lets any authenticated tenant read cross-tenant data."
        - id: "ipv6-mapped"
          label: "ip.is_private misses ::ffff:169.254.169.254 unless .ipv4_mapped is unwrapped"
          is_correct: true
          explanation: "IPv4-mapped IPv6 addresses return False for IPv6Address.is_private unless unwrapped."
        - id: "status-code"
          label: "Using HTTP 400 instead of 418 breaks FastAPI validation"
          is_correct: false
          explanation: "HTTP 400 is valid for rejected outbound SSRF targets."
""",
        encoding="utf-8",
    )


def test_loader_accepts_non_terminal_modes_and_module_optional_flags(tmp_path: Path) -> None:
    curr_dir = tmp_path / "curriculum"
    _write_assessment_curriculum(curr_dir)

    loaded = CurriculumLoader(curr_dir).load()
    assert len(loaded.modules) == 2
    assert loaded.modules[0].id == "module-00"
    assert loaded.modules[0].track == "fast-track"
    assert loaded.modules[0].optional is True
    assert loaded.modules[1].optional is False

    assert [lesson.id for lesson in loaded.lessons] == ["00-01", "01-01", "01-02"]
    assert loaded.lessons_by_id["00-01"].mode == "BRIEFING"
    assert loaded.lessons_by_id["01-01"].mode == "TRADE_OFF_QUIZ"
    assert loaded.lessons_by_id["01-02"].mode == "PR_REVIEW"
    assert loaded.lessons_by_id["01-02"].assessment is not None
    assert loaded.lessons_by_id["01-02"].assessment.diff_filename == "webhook_router.py"
    assert inspect_learner_code_gaps(loaded.lessons_by_id["01-02"], {}) == []


def test_loader_rejects_invalid_assessment_specs(tmp_path: Path) -> None:
    curr_dir = tmp_path / "curriculum"
    _write_assessment_curriculum(curr_dir)
    # Break 00-01 by removing all correct options
    bad_yaml = """id: "00-01"
moduleId: "module-00"
moduleTitle: "Module 0"
title: "Broken Quiz"
objective: "Should fail validation."
mode: TRADE_OFF_QUIZ
xp: 50
assessment:
  questions:
    - id: "q1"
      prompt: "No right answer"
      options:
        - id: "a"
          label: "Wrong 1"
          is_correct: false
          explanation: "Nope"
        - id: "b"
          label: "Wrong 2"
          is_correct: false
          explanation: "Nope"
"""
    (curr_dir / "module-00-fast-track" / "00-01-briefing" / "lesson.yaml").write_text(
        bad_yaml,
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="at least 1 correct option"):
        CurriculumLoader(curr_dir).load()


def test_assessment_api_anti_spoiler_and_idempotent_grading(tmp_path: Path) -> None:
    curr_dir = tmp_path / "curriculum"
    _write_assessment_curriculum(curr_dir)
    settings = Settings(
        db_path=tmp_path / "progress.db",
        curriculum_dir=curr_dir,
        web_dist_dir=tmp_path / "missing_dist",
    )
    client = TestClient(create_app(settings))

    # Module optional/track flags propagated on /api/curriculum
    curr = client.get("/api/curriculum")
    assert curr.status_code == 200
    mods = curr.json()["modules"]
    assert mods[0]["track"] == "fast-track"
    assert mods[0]["optional"] is True

    # Anti-spoiler projection: GET /api/lessons/{id} must NOT leak isCorrect or explanation
    detail_resp = client.get("/api/lessons/01-02")
    assert detail_resp.status_code == 200
    raw_text = json.dumps(detail_resp.json())
    assert "isCorrect" not in raw_text
    assert "is_correct" not in raw_text
    assert "explanation" not in raw_text
    assert detail_resp.json()["assessment"]["diffFilename"] == "webhook_router.py"
    assert detail_resp.json()["assessment"]["questions"][0]["options"] == [
        {"id": "bola", "label": "Removed tenant check re-introduces BOLA (OWASP API1)"},
        {
            "id": "ipv6-mapped",
            "label": "ip.is_private misses ::ffff:169.254.169.254 unless .ipv4_mapped is unwrapped",
        },
        {
            "id": "status-code",
            "label": "Using HTTP 400 instead of 418 breaks FastAPI validation",
        },
    ]

    # Submitting /run on an assessment stage fails cleanly with 400
    bad_run = client.post("/api/lessons/01-02/run", json={"files": {}})
    assert bad_run.status_code == 400

    # Partial multi-select answer fails cleanly, returns explanations, awards 0 XP
    partial_resp = client.post(
        "/api/lessons/01-02/assess",
        json={"answers": {"q-sec": ["bola"]}},
    )
    assert partial_resp.status_code == 200
    partial = partial_resp.json()
    assert partial["passed"] is False
    assert partial["score"] == 0
    assert partial["total"] == 1
    assert partial["xpAwarded"] == 0
    assert partial["progress"]["status"] == "IN_PROGRESS"
    assert partial["hero"]["earnedXp"] == 0
    assert len(partial["questions"][0]["options"]) == 3
    assert all(opt["explanation"] for opt in partial["questions"][0]["options"])

    # Exact answer passes, persists completion, and awards XP
    pass_resp = client.post(
        "/api/lessons/01-02/assess",
        json={"answers": {"q-sec": ["bola", "ipv6-mapped"]}},
    )
    assert pass_resp.status_code == 200
    passed = pass_resp.json()
    assert passed["passed"] is True
    assert passed["score"] == 1
    assert passed["total"] == 1
    assert passed["xpAwarded"] == 150
    assert passed["progress"]["status"] == "COMPLETED"
    assert passed["hero"]["earnedXp"] == 150

    # Repeat submission is idempotent: XP is NOT double-counted
    repeat_resp = client.post(
        "/api/lessons/01-02/assess",
        json={"answers": {"q-sec": ["bola", "ipv6-mapped"]}},
    )
    assert repeat_resp.status_code == 200
    repeat = repeat_resp.json()
    assert repeat["passed"] is True
    assert repeat["xpAwarded"] == 0
    assert repeat["hero"]["earnedXp"] == 150
