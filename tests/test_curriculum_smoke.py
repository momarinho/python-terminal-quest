from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pyquest.api.app import create_app
from pyquest.config import Settings
from pyquest.curriculum.loader import CurriculumLoader
from pyquest.domain.models import ASSESSMENT_MODES
from pyquest.persistence.store import HERO_TIERS, compute_hero_status
from pyquest.runner.grader import PytestGrader

REPO_ROOT = Path(__file__).resolve().parents[1]
CURRICULUM_DIR = REPO_ROOT / "curriculum"


def test_curriculum_loads_all_14_modules_88_stages_and_3_gates() -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    assert len(loaded.modules) == 14
    assert len(loaded.lessons) == 88
    assert [m.id for m in loaded.modules] == [
        "module-00",
        "module-01",
        "module-02",
        "module-03",
        "module-04",
        "module-05",
        "module-06",
        "module-07",
        "module-08",
        "module-09",
        "module-10",
        "module-11",
        "module-12",
        "module-13",
    ]
    assert loaded.modules[0].id == "module-00"
    assert loaded.modules[0].optional is True
    assert loaded.modules[0].track == "Optional Appendix"
    assert loaded.modules[0].badge == "Python Spine"

    ids = [lesson.id for lesson in loaded.lessons]
    for stage_id, boss_id in (
        ("00-09", "00-10"),
        ("01-05", "01-06"),
        ("02-05", "02-06"),
        ("03-05", "03-06"),
        ("04-05", "04-06"),
        ("05-05", "05-06"),
        ("06-05", "06-06"),
        ("07-05", "07-06"),
        ("08-05", "08-06"),
        ("09-05", "09-06"),
        ("10-05", "10-06"),
        ("11-05", "11-06"),
        ("12-05", "12-06"),
        ("13-05", "13-06"),
    ):
        assert ids.index(stage_id) + 1 == ids.index(boss_id)

    boss_lessons = [lesson for lesson in loaded.lessons if lesson.kind == "BOSS"]
    assert [b.id for b in boss_lessons] == [
        "00-10",
        "01-06",
        "02-06",
        "03-06",
        "04-06",
        "05-06",
        "06-06",
        "07-06",
        "08-06",
        "09-06",
        "10-06",
        "11-06",
        "12-06",
        "13-06",
    ]

    assert len(loaded.projects) == 3
    assert [p.id for p in loaded.projects] == [
        "proj-01-multi-tenant-rag-context-pilot",
        "proj-02-hardened-mcp-harness-eval-suite",
        "proj-03-production-ai-gateway-voice-deployment",
    ]
    assert [p.required_modules_completed for p in loaded.projects] == [5, 9, 13]

    for mod in loaded.modules:
        assert mod.insight is not None, f"{mod.id} missing insight metadata"
        assert mod.insight.linkedin_angle.hook.strip(), f"{mod.id} missing linkedinAngle.hook"
        assert mod.insight.linkedin_angle.python_insight.strip()
        assert mod.insight.boss_linkedin_angle is not None, f"{mod.id} missing bossLinkedinAngle"
        assert len(mod.insight.reflection_prompts) >= 1, f"{mod.id} missing reflectionPrompts"

    assert [threshold for _, threshold, _, _ in HERO_TIERS] == [0, 3, 6, 10, 13]
    assert compute_hero_status(10, 60, 6000).title == "Backend Architect"
    assert compute_hero_status(13, 78, 9000).title == "Principal Forward-Deployed AI Engineer"

    for lesson in loaded.lessons:
        assert len(lesson.concept_markdown.strip()) >= 400, (
            f"{lesson.id} concept.md too short ({len(lesson.concept_markdown.strip())} chars)"
        )
        if lesson.mode in ASSESSMENT_MODES:
            assert lesson.assessment is not None
            assert len(lesson.assessment.questions) >= 1
        else:
            assert len(lesson.hints) == 3, f"{lesson.id} must have exactly 3 hints"
            assert all(h.strip() for h in lesson.hints), f"{lesson.id} contains blank hint"
            assert len(set(lesson.hints)) == 3, f"{lesson.id} hints must be distinct"
            assert lesson.entry_file in lesson.starter_files
            assert lesson.entry_file in lesson.solution_files


@pytest.mark.parametrize(
    "lesson_id",
    [
        lesson.id
        for lesson in CurriculumLoader(CURRICULUM_DIR).load().lessons
        if lesson.mode not in ASSESSMENT_MODES
    ],
)
def test_starter_fails_and_solution_passes(lesson_id: str) -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    lesson = loaded.lessons_by_id[lesson_id]
    grader = PytestGrader()

    starter_res = grader.grade(lesson, lesson.starter_files)
    assert starter_res.passed is False, f"{lesson_id} starter unexpectedly passed"
    assert starter_res.stage != "SYNTAX", f"{lesson_id} starter has syntax errors: {starter_res.diagnostics}"

    solution_res = grader.grade(lesson, lesson.solution_files)
    assert solution_res.passed is True, (
        f"{lesson_id} solution failed: {solution_res.summary} | {solution_res.test_cases}"
    )
    assert solution_res.stage == "PASSED"
    assert len(solution_res.test_cases) >= 2
    assert solution_res.lint_diagnostics == [], (
        f"{lesson_id} solution has ruff diagnostics: {solution_res.lint_diagnostics}"
    )


def test_all_assessment_stages_anti_spoiler_and_grading(tmp_path: Path) -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    assessment_lessons = [lesson for lesson in loaded.lessons if lesson.mode in ASSESSMENT_MODES]
    assert [lesson.id for lesson in assessment_lessons] == [
        "00-01",
        "01-01",
        "01-05",
        "02-01",
        "03-01",
        "03-04",
        "04-01",
        "04-05",
        "05-01",
        "06-01",
        "06-05",
        "07-01",
        "08-01",
        "08-05",
        "09-01",
        "10-01",
        "10-05",
        "11-01",
        "11-05",
        "12-01",
        "12-04",
        "12-05",
        "13-01",
    ]

    client = TestClient(
        create_app(
            Settings(
                db_path=tmp_path / "assess.db",
                curriculum_dir=CURRICULUM_DIR,
                web_dist_dir=tmp_path / "missing_dist",
            )
        )
    )
    for lesson in assessment_lessons:
        assert lesson.assessment is not None
        detail_res = client.get(f"/api/lessons/{lesson.id}")
        assert detail_res.status_code == 200
        raw_json = detail_res.text
        assert "isCorrect" not in raw_json
        assert "explanation" not in raw_json

        wrong_answers = {
            q.id: [opt.id for opt in q.options if not opt.is_correct][:1]
            for q in lesson.assessment.questions
        }
        fail_res = client.post(f"/api/lessons/{lesson.id}/assess", json={"answers": wrong_answers})
        assert fail_res.status_code == 200
        assert fail_res.json()["passed"] is False

        right_answers = {
            q.id: [opt.id for opt in q.options if opt.is_correct]
            for q in lesson.assessment.questions
        }
        pass_res = client.post(f"/api/lessons/{lesson.id}/assess", json={"answers": right_answers})
        assert pass_res.status_code == 200
        assert pass_res.json()["passed"] is True
        assert pass_res.json()["xpAwarded"] == lesson.xp
