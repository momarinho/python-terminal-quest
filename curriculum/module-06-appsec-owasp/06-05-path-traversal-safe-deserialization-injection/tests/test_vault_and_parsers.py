from pathlib import Path

import pytest
from safe_parsers import build_export_command, load_safe_yaml_config, validate_sort_column
from vault import read_artifact, save_artifact


def test_vault_save_read_and_traversal_symlink_guards(tmp_path: Path) -> None:
    saved = save_artifact(tmp_path, "sub/report.json", b'{"ok":true}')
    assert saved.is_file()
    assert read_artifact(tmp_path, "sub/report.json") == b'{"ok":true}'

    outside = tmp_path.parent / f"outside_{tmp_path.name}.txt"
    outside.write_text("TOP_SECRET", encoding="utf-8")
    symlink_target = tmp_path / "escape.txt"
    symlink_target.symlink_to(outside)

    for bad_path in ("../escape.txt", "/etc/passwd", "evil\x00.txt", "run.py", "escape.txt"):
        with pytest.raises(ValueError):
            save_artifact(tmp_path, bad_path, b"x")
        with pytest.raises(ValueError):
            read_artifact(tmp_path, bad_path)

    with pytest.raises(ValueError):
        save_artifact(tmp_path, "big.txt", b"123456", max_bytes=4)
    with pytest.raises(FileNotFoundError):
        read_artifact(tmp_path, "missing.txt")


def test_safe_yaml_rejects_python_tags_depth_and_non_dict() -> None:
    cfg = load_safe_yaml_config("service: billing\nlimits:\n  rpm: 120\n")
    assert cfg["service"] == "billing"

    with pytest.raises(ValueError):
        load_safe_yaml_config("!!python/object/apply:os.system ['echo pwned']")
    with pytest.raises(ValueError):
        load_safe_yaml_config("- just_a_list")
    with pytest.raises(ValueError):
        load_safe_yaml_config("a:\n  b:\n    c:\n      d: 1\n", max_depth=3)


def test_safe_yaml_blocks_alias_bombs_before_expansion() -> None:
    # Billion-laughs payload well under max_bytes that expands exponentially if safe_load runs first
    alias_bomb = (
        "a: &a [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]\n"
        "b: &b [*a, *a, *a, *a, *a, *a, *a, *a, *a, *a]\n"
        "c: &c [*b, *b, *b, *b, *b, *b, *b, *b, *b, *b]\n"
        "d: &d [*c, *c, *c, *c, *c, *c, *c, *c, *c, *c]\n"
        "e: &e [*d, *d, *d, *d, *d, *d, *d, *d, *d, *d]\n"
        "f: &f [*e, *e, *e, *e, *e, *e, *e, *e, *e, *e]\n"
        "g: &g [*f, *f, *f, *f, *f, *f, *f, *f, *f, *f]\n"
        "h: [*g, *g, *g, *g, *g, *g, *g, *g, *g, *g]\n"
    )
    with pytest.raises(ValueError):
        load_safe_yaml_config(alias_bomb)

    shallow_alias = "a: &a [1, 2]\nb: [*a, *a]\n"
    with pytest.raises(ValueError):
        load_safe_yaml_config(shallow_alias, max_depth=4)


def test_command_option_and_sql_column_allowlists() -> None:
    assert build_export_command("/var/logs", "ERR_500") == [
        "grep",
        "-rn",
        "--",
        "ERR_500",
        "/var/logs",
    ]
    with pytest.raises(ValueError):
        build_export_command("/var/logs", "--exclude-from=/etc/passwd")
    assert validate_sort_column(" created_at ", {"id", "created_at"}) == "created_at"
    with pytest.raises(ValueError):
        validate_sort_column("created_at; DROP TABLE users;--", {"id", "created_at"})
