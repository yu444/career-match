"""Unit tests for :mod:`career.commands` and ``career.__main__`` (guide §5, tests 40-49)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import NetError, NotInitialised, UsageError, commands, csvdb
from career import ws as ws_mod
from career.__main__ import main
from career.commands import HUMAN_ONLY, cmd_init

EXPECTED_TEMPLATES = {
    "01_state_and_roadmap.md": """# State and roadmap

## Baseline

<!-- Agent fills ### Skills, ### Values, ### Work style and the other UC-05 headings. -->

## Roadmap

<!-- Agent fills the roadmap (UC-05). -->
""",
    "02_market_research.md": """# Market research

<!-- Agent adds "Last refreshed: YYYY-MM-DD", ## Role benchmarks and the other UC-06 sections. -->

## Target companies

<!-- One line per company: <Company> <vendor> <token> -->
""",
    "04_master_evidence.md": """# Master evidence

<!-- One bullet per item, e.g. - E-001 [public] Cut build time from 40 min to 12 min -->
""",
    "05_interview_prep.md": """# Interview prep

<!-- Agent adds ## Dossier <id> and ## Offer <id> sections (UC-15, UC-17). -->
""",
    "06_feedback_log.md": """# Feedback log

| date | id | event | detail |
|---|---|---|---|
""",
}


def expected_template(name: str) -> str:
    if name == "03_opportunities.csv":
        return ",".join(csvdb.COLUMNS) + "\n"
    return EXPECTED_TEMPLATES[name]


def test_cmd_init_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws_path = tmp_path / "ws"
    assert cmd_init(ws_path) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "created inbox/jds/",
        "created outputs/",
        *(f"created {name}" for name in ws_mod.FILES),
    ]
    for name in ws_mod.DIRS:
        assert (ws_path / name).is_dir()
    for name in ws_mod.FILES:
        assert (ws_path / name).read_text(encoding="utf-8") == expected_template(name)


def test_cmd_init_twice_unchanged(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    capsys.readouterr()
    before = {name: (ws_path / name).read_bytes() for name in ws_mod.FILES}
    assert cmd_init(ws_path) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 8
    assert all(line.startswith("exists ") for line in lines)
    assert {name: (ws_path / name).read_bytes() for name in ws_mod.FILES} == before


def test_cmd_init_repairs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    capsys.readouterr()
    (ws_path / "03_opportunities.csv").unlink()
    (ws_path / "outputs").rmdir()
    assert cmd_init(ws_path) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 8
    assert [line for line in lines if line.startswith("created ")] == [
        "created outputs/",
        "created 03_opportunities.csv",
    ]


def test_templates_have_no_text_outside_comments() -> None:
    for name in ws_mod.FILES:
        if not name.endswith(".md"):
            continue
        for line in ws_mod.strip_comments(commands.TEMPLATES[name]).splitlines():
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            assert name == "06_feedback_log.md" and text.startswith("|"), (name, text)


def test_refuse_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_AGENT", "1")
    for command in HUMAN_ONLY:
        with pytest.raises(UsageError):
            commands.refuse_agent(command)
    commands.refuse_agent("init")
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    commands.refuse_agent("approve")
    monkeypatch.setenv("CAREER_AGENT", "0")
    commands.refuse_agent("approve")


def test_main_init_flag_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CAREER_WORKSPACE", str(tmp_path / "env"))
    flag = tmp_path / "flag"
    assert main(["init", "--workspace", str(flag)]) == 0
    assert (flag / "01_state_and_roadmap.md").is_file()
    assert not (tmp_path / "env").exists()
    top = tmp_path / "top"
    assert main(["--workspace", str(top), "init"]) == 0
    assert (top / "01_state_and_roadmap.md").is_file()
    top2 = tmp_path / "top2"
    sub = tmp_path / "sub"
    assert main(["--workspace", str(top2), "init", "--workspace", str(sub)]) == 0
    assert (sub / "01_state_and_roadmap.md").is_file()
    assert not top2.exists()
    capsys.readouterr()


@pytest.mark.parametrize(
    ("error", "code"),
    [(NotInitialised("m"), 3), (UsageError("m"), 2), (NetError("m"), 3)],
)
def test_main_maps_exceptions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
    code: int,
) -> None:
    def raise_error(ws: Path) -> int:
        raise error

    monkeypatch.setattr(commands, "cmd_init", raise_error)
    assert main(["init", "--workspace", str(tmp_path / "ws")]) == code
    assert capsys.readouterr().err == "m\n"


def test_main_no_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "usage: career" in capsys.readouterr().err


def test_main_unknown_command() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["bogus"])
    assert exc.value.code == 2


def test_main_cleans_tmp_at_start(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    capsys.readouterr()
    leftover = ws_path / "03_opportunities.csv.tmp"
    leftover.write_text("partial", encoding="utf-8")
    assert main(["init", "--workspace", str(ws_path)]) == 0
    assert not leftover.exists()
