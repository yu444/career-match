"""Unit tests for the research check, targets listing and fetch helpers (guide §5)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from career import NotInitialised, checks, commands, fetch
from career import ws as ws_mod
from career.checks import RESEARCH_SECTIONS, Target

TODAY = date(2026, 12, 7)
DEFAULT_TABLE = "| company | vendor | token |\n|---|---|---|\n| Acme | greenhouse | acme |"


def research(
    date_line: str | None = "Last refreshed: 2026-12-01",
    sections: tuple[str, ...] = RESEARCH_SECTIONS,
    bullet: str = "- Data Engineer EUR 140000-170000 https://salaries.example/de",
    table: str = DEFAULT_TABLE,
) -> str:
    lines = ["# Market research", ""]
    if date_line is not None:
        lines.extend([date_line, ""])
    for name in sections:
        lines.extend([f"## {name}", ""])
        if name == "Compensation benchmarks":
            lines.extend([bullet, ""])
        elif name == "Target companies":
            lines.extend([table, ""])
        else:
            lines.extend(["Data.", ""])
    return "\n".join(lines) + "\n"


def w1(base: Path, **overrides: object) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, research(**overrides))
    return ws


def line_of(text: str, needle: str) -> int:
    return text.split("\n").index(needle) + 1


def test_valid_research_passes(tmp_path: Path) -> None:
    ws = w1(tmp_path)
    assert checks.check_research(ws, TODAY) == []


def test_tc52_missing_date(tmp_path: Path) -> None:
    """TC-52 missing and 31-day dates fail; 30 days passes."""
    ws = w1(tmp_path, date_line=None)
    errors = checks.check_research(ws, TODAY)
    assert any("missing Last refreshed" in error for error in errors)


def test_tc52_31_days_fails(tmp_path: Path) -> None:
    """TC-52 missing and 31-day dates fail; 30 days passes."""
    ws = w1(tmp_path, date_line="Last refreshed: 2026-11-06")
    errors = checks.check_research(ws, TODAY)
    assert any("older than 30 days" in error for error in errors)


def test_tc52_30_days_passes(tmp_path: Path) -> None:
    """TC-52 missing and 31-day dates fail; 30 days passes."""
    ws = w1(tmp_path, date_line="Last refreshed: 2026-11-07")
    assert checks.check_research(ws, TODAY) == []


def test_future_date_passes(tmp_path: Path) -> None:
    ws = w1(tmp_path, date_line="Last refreshed: 2026-12-20")
    assert checks.check_research(ws, TODAY) == []


def test_bad_date(tmp_path: Path) -> None:
    ws = w1(tmp_path, date_line="Last refreshed: 2026-02-30")
    assert checks.check_research(ws, TODAY) == [f"{checks.RESEARCH_FILE}:3: bad Last refreshed date"]


def test_date_line_wrong_spelling() -> None:
    for line in ("Last refreshed:2026-12-01", "last refreshed: 2026-12-01"):
        errors = checks.research_date_errors(research(date_line=line), TODAY)
        assert any("missing Last refreshed" in error for error in errors)


def test_date_in_comment_ignored(tmp_path: Path) -> None:
    text = research(date_line=None).replace(
        "# Market research\n", "# Market research\n\n<!-- Last refreshed: 2026-12-01 -->\n", 1
    )
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, text)
    errors = checks.check_research(ws, TODAY)
    assert any("missing Last refreshed" in error for error in errors)


def test_date_line_indented_ignored(tmp_path: Path) -> None:
    """The date line must start at line start, so an indented one is missing."""
    ws = w1(tmp_path, date_line="  Last refreshed: 2026-12-01")
    errors = checks.check_research(ws, TODAY)
    assert any("missing Last refreshed" in error for error in errors)


def test_date_trailing_spaces_pass(tmp_path: Path) -> None:
    ws = w1(tmp_path, date_line="Last refreshed: 2026-12-01   ")
    assert checks.check_research(ws, TODAY) == []


@pytest.mark.parametrize("missing", RESEARCH_SECTIONS)
def test_tc53_each_section_missing(tmp_path: Path, missing: str) -> None:
    """TC-53 each required section is reported when deleted."""
    ws = w1(tmp_path, sections=tuple(name for name in RESEARCH_SECTIONS if name != missing))
    errors = checks.check_research(ws, TODAY)
    assert any(f"missing ## {missing}" in error for error in errors)


def test_tc54_bullet_errors(tmp_path: Path) -> None:
    """TC-54 one bullet lacks a URL and another lacks a range."""
    bullet_a = "- Data Engineer EUR 140000-170000"
    bullet_b = "- Data Scientist https://salaries.example/ds"
    text = research(bullet=f"{bullet_a}\n{bullet_b}")
    ws = w1(tmp_path, bullet=f"{bullet_a}\n{bullet_b}")
    errors = checks.check_research(ws, TODAY)
    assert len(errors) == 2
    assert (
        f"{checks.RESEARCH_FILE}:{line_of(text, bullet_a)}: compensation bullet needs an http(s) URL" in errors
    )
    assert (
        f"{checks.RESEARCH_FILE}:{line_of(text, bullet_b)}: compensation bullet needs a range <CUR> <low>-<high>"
        in errors
    )


def test_bullet_missing_both(tmp_path: Path) -> None:
    bullet = "- Data Engineer no details"
    text = research(bullet=bullet)
    ws = w1(tmp_path, bullet=bullet)
    errors = checks.check_research(ws, TODAY)
    line = line_of(text, bullet)
    assert len(errors) == 2
    assert f"{checks.RESEARCH_FILE}:{line}: compensation bullet needs a range <CUR> <low>-<high>" in errors
    assert f"{checks.RESEARCH_FILE}:{line}: compensation bullet needs an http(s) URL" in errors


def test_prose_in_comp_section_ok(tmp_path: Path) -> None:
    ws = w1(tmp_path, bullet="Market salaries rose this quarter.")
    assert checks.check_research(ws, TODAY) == []


def test_indented_bullet_checked(tmp_path: Path) -> None:
    """A bullet is any line whose lstrip() starts with '- ', indented or not."""
    ws = w1(tmp_path, bullet="  - Data Engineer no details")
    errors = checks.check_research(ws, TODAY)
    assert len(errors) == 2
    assert all("compensation bullet" in error for error in errors)


def test_bullet_outside_compensation_ignored(tmp_path: Path) -> None:
    text = research().replace("Data.", "- Bad bullet without range or URL", 1)
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, text)
    assert checks.check_research(ws, TODAY) == []


def test_empty_section_body_ok(tmp_path: Path) -> None:
    text = research().replace("## Skill demand\n\nData.", "## Skill demand")
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, text)
    assert checks.check_research(ws, TODAY) == []


def test_tc55_unknown_vendor(tmp_path: Path) -> None:
    """TC-55 a vendor outside the list is reported."""
    text = research(table="| company | vendor | token |\n|---|---|---|\n| Acme | workday | acme |")
    assert checks.target_errors(text) == [f"{checks.RESEARCH_FILE}:{line_of(text, '| Acme | workday | acme |')}: "
                                          "unknown vendor workday"]


def test_vendor_case_sensitive() -> None:
    text = research(table="| company | vendor | token |\n|---|---|---|\n| Acme | Greenhouse | acme |")
    assert any("unknown vendor" in error for error in checks.target_errors(text))


def test_tc56_listed_vendor_no_token() -> None:
    """TC-56 a listed vendor with an empty token is reported."""
    text = research(table="| company | vendor | token |\n|---|---|---|\n| Foo | lever | |")
    assert checks.target_errors(text) == [f"{checks.RESEARCH_FILE}:{line_of(text, '| Foo | lever | |')}: "
                                          "vendor lever has no token"]


def test_tc57_duplicate_company() -> None:
    """TC-57 a company listed twice is reported on the second line."""
    text = research(
        table="| company | vendor | token |\n|---|---|---|\n| Acme | greenhouse | acme |\n| Acme | lever | acme2 |"
    )
    assert checks.target_errors(text) == [
        f"{checks.RESEARCH_FILE}:{line_of(text, '| Acme | lever | acme2 |')}: duplicate company Acme"
    ]


def test_row_wrong_cell_count() -> None:
    text = research(table="| company | vendor | token |\n|---|---|---|\n| Acme | greenhouse |")
    assert checks.target_errors(text) == [
        f"{checks.RESEARCH_FILE}:{line_of(text, '| Acme | greenhouse |')}: "
        "target row needs | company | vendor | token |"
    ]


def test_row_no_company() -> None:
    row = "|  |  |  |"
    text = research(table=f"| company | vendor | token |\n|---|---|---|\n{row}")
    assert checks.target_errors(text) == [f"{checks.RESEARCH_FILE}:{line_of(text, row)}: target row has no company"]


def test_missing_target_section_once(tmp_path: Path) -> None:
    ws = w1(tmp_path, sections=tuple(name for name in RESEARCH_SECTIONS if name != "Target companies"))
    errors = checks.check_research(ws, TODAY)
    assert len([error for error in errors if "missing ## Target companies" in error]) == 1


def test_empty_table_valid() -> None:
    text = research(table="| company | vendor | token |\n|---|---|---|")
    assert checks.target_errors(text) == []
    assert checks.parse_targets(text) == []


def test_parse_targets() -> None:
    text = research(table=f"{DEFAULT_TABLE}\n| Beta | | |")
    assert checks.parse_targets(text) == [Target("Acme", "greenhouse", "acme"), Target("Beta", "", "")]


def test_parse_targets_skips_bad_rows() -> None:
    text = research(table=f"{DEFAULT_TABLE}\n| X | lever |\n| Y | lever | t | z |")
    assert checks.parse_targets(text) == [Target("Acme", "greenhouse", "acme")]


def test_target_rows_outside_section_ignored() -> None:
    """Only the body of ``## Target companies`` is parsed."""
    text = research().replace("# Market research\n", "# Market research\n\n| Z | workday | z |\n", 1)
    assert checks.target_errors(text) == []
    assert checks.parse_targets(text) == [Target("Acme", "greenhouse", "acme")]


def test_target_errors_missing_section_only() -> None:
    text = research(sections=tuple(name for name in RESEARCH_SECTIONS if name != "Target companies"))
    assert checks.target_errors(text) == [f"{checks.RESEARCH_FILE}:1: missing ## Target companies"]


def test_target_header_case_insensitive() -> None:
    text = research(table="| Company | Vendor | Token |\n|---|---|---|\n| Acme | greenhouse | acme |")
    assert checks.target_errors(text) == []
    assert checks.parse_targets(text) == [Target("Acme", "greenhouse", "acme")]


def test_empty_vendor_with_token_valid() -> None:
    text = research(table="| company | vendor | token |\n|---|---|---|\n| Beta | | tok |")
    assert checks.target_errors(text) == []
    assert checks.parse_targets(text) == [Target("Beta", "", "tok")]


def test_targets_missing_section(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path, sections=tuple(name for name in RESEARCH_SECTIONS if name != "Target companies"))
    capsys.readouterr()
    assert commands.cmd_targets(ws) == 1
    assert "missing ## Target companies" in capsys.readouterr().out


def test_check_research_merges_pii(tmp_path: Path) -> None:
    text = research().replace("Data.", "Contact jane@example.com.")
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, text)
    errors = checks.check_research(ws, TODAY)
    assert any("pii email" in error for error in errors)
    assert "jane" not in "\n".join(errors)


def test_cmd_check_research_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands.clock, "today", lambda: TODAY)
    ws = w1(tmp_path / "valid")
    capsys.readouterr()
    assert commands.cmd_check(ws, "research") == 0
    assert capsys.readouterr().out == "ok\n"

    invalid = w1(tmp_path / "invalid", date_line=None)
    capsys.readouterr()
    assert commands.cmd_check(invalid, "research") == 1
    assert "missing Last refreshed" in capsys.readouterr().out


def test_tc58_targets_empty_vendor(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-58 an empty vendor prints '-' for both vendor and token."""
    ws = w1(tmp_path, table="| company | vendor | token |\n|---|---|---|\n| Beta | | |")
    capsys.readouterr()
    assert commands.cmd_targets(ws) == 0
    assert capsys.readouterr().out == "Beta - -\n"


def test_targets_lists_rows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path)
    capsys.readouterr()
    assert commands.cmd_targets(ws) == 0
    assert capsys.readouterr().out == "Acme greenhouse acme\n"


def test_targets_invalid_table(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path, table="| company | vendor | token |\n|---|---|---|\n| Acme | workday | acme |")
    capsys.readouterr()
    assert commands.cmd_targets(ws) == 1
    out = capsys.readouterr().out
    assert "unknown vendor workday" in out
    assert "Acme" not in out


def test_targets_ignores_stale_date(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path, date_line="Last refreshed: 2026-01-01")
    capsys.readouterr()
    assert commands.cmd_targets(ws) == 0
    assert capsys.readouterr().out == "Acme greenhouse acme\n"


def test_targets_not_initialised(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(NotInitialised):
        commands.cmd_targets(empty)


def test_assign_ids_cross_slug(tmp_path: Path) -> None:
    paths = [tmp_path / "a-2.md", tmp_path / "a.md", tmp_path / "a.txt"]
    for path in paths:
        path.write_text("", encoding="utf-8")
    assert fetch.assign_ids(paths) == ["a-2", "a", "a-3"]


def test_slug() -> None:
    assert fetch.slug("Acme Corp. (SG)") == "acme-corp-sg"
    assert fetch.slug("--A_b--") == "a-b"
    assert fetch.slug("foo-bar") == "foo-bar"


def test_slug_empty_and_case() -> None:
    assert fetch.slug("") == ""
    assert fetch.slug("A") == "a"


def test_assign_ids_empty() -> None:
    assert fetch.assign_ids([]) == []
