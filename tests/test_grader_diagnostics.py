from pathlib import Path

from pyquest.curriculum.loader import CurriculumLoader
from pyquest.runner.grader import PytestGrader, check_python_syntax, summarize_failure_text

REPO_ROOT = Path(__file__).resolve().parents[1]
CURRICULUM_DIR = REPO_ROOT / "curriculum"


def test_syntax_error_extracts_file_line_and_column() -> None:
    diags = check_python_syntax({"pricing.py": "def broken(:\n    return 1\n"})
    assert len(diags) == 1
    assert diags[0].file == "pricing.py"
    assert diags[0].line == 1
    assert diags[0].column is not None and diags[0].column >= 1
    assert "SyntaxError" in diags[0].message


def test_indentation_error_extracts_exact_line() -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    lesson = loaded.lessons_by_id["00-02"]
    grader = PytestGrader()

    result = grader.grade(
        lesson,
        {"pricing.py": "def resolve_tier_rate(rule):\nreturn 1\n"},
    )
    assert result.passed is False
    assert result.stage == "SYNTAX"
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0].file == "pricing.py"
    assert result.diagnostics[0].line == 2
    assert "IndentationError" in result.diagnostics[0].message


def test_assertion_error_formats_crisp_root_cause() -> None:
    raw_junit_body = """
    def test_total():
>       assert compute_invoice_total("0.10", 3) == Decimal("0.30")
E       AssertionError: assert Decimal('0.31') == Decimal('0.30')
E        +  where Decimal('0.31') = compute_invoice_total('0.10', 3)
    """
    summary = summarize_failure_text("AssertionError", raw_junit_body)
    assert summary.startswith("AssertionError:")
    assert "Decimal('0.31') == Decimal('0.30')" in summary
    assert "def test_total" not in summary


def test_grader_reports_assertion_failure_on_lesson() -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    lesson = loaded.lessons_by_id["00-02"]
    grader = PytestGrader()
    res = grader.grade(lesson, lesson.starter_files)
    assert res.passed is False
    assert res.stage == "TEST"
    assert any(not tc.passed for tc in res.test_cases)


def test_grader_rejects_forbidden_submission_paths() -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    lesson = loaded.lessons_by_id["00-02"]
    grader = PytestGrader()

    for bad_path in ("conftest.py", "sub/conftest.py", "tests/test_hack.py", "../escape.py"):
        res = grader.grade(lesson, {bad_path: "def nope(): pass\n"})
        assert res.passed is False
        assert res.stage == "SYNTAX"
        assert "Forbidden file path" in res.summary


def test_ruff_diagnostics_run_for_module_1_plus_and_skip_module_0() -> None:
    loaded = CurriculumLoader(CURRICULUM_DIR).load()
    grader = PytestGrader()

    m1_lesson = loaded.lessons_by_id["01-02"]
    m1_dirty = {
        k: (v + "\nimport sys\n" if k.endswith(".py") else v)
        for k, v in m1_lesson.solution_files.items()
    }
    m1_res = grader.grade(m1_lesson, m1_dirty)
    assert m1_res.passed is True
    assert any(
        d.code == "F401" and d.file.endswith(".py") and d.line >= 1 and d.col >= 1
        for d in m1_res.lint_diagnostics
    )

    # Non-.py reference files (like incident.log) must never cause ruff errors
    m2_lesson = loaded.lessons_by_id["02-06"]
    m2_res = grader.grade(m2_lesson, m2_lesson.solution_files)
    assert m2_res.passed is True
    assert m2_res.lint_diagnostics == []

    # Optional Module 0 skips ruff static diagnostics cleanly
    m0_lesson = loaded.lessons_by_id["00-02"]
    m0_dirty = {
        k: (v + "\nimport sys\n" if k.endswith(".py") else v)
        for k, v in m0_lesson.solution_files.items()
    }
    m0_res = grader.grade(m0_lesson, m0_dirty)
    assert m0_res.passed is True
    assert m0_res.lint_diagnostics == []
