"""Unit tests for UC-20 career match and the shipped skill list (TC-189)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from career import hints, match
from career.__main__ import _parser, main

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run each test without the developer's agent or workspace variables."""
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    monkeypatch.delenv("CAREER_WORKSPACE", raising=False)


def _write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def _run(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_tc189_skill_list() -> None:
    """TC-189 The shipped skill list has no duplicate name or alias and is packaged."""
    skills = match.load_skills()
    assert len(skills) >= 60
    seen: set[str] = set()
    display_names: set[str] = set()
    banned: set[str] = set()
    for names in skills:
        for name in names:
            banned.add(name.lstrip("=~").lower())
            if name.startswith("~"):
                continue
            key = name.lstrip("=").lower()
            assert key not in seen, name
            seen.add(key)
        display = names[0].lstrip("=~").lower()
        assert display not in display_names, names[0]
        display_names.add(display)
    assert "go" not in banned
    assert "r" not in banned
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "skills.txt" in pyproject["tool"]["setuptools"]["package-data"]["career"]


def test_skill_list_has_the_named_skills() -> None:
    """The shipped skill list includes the core skills and Golang."""
    skills = match.load_skills()
    for item in (
        ["Python"],
        ["SQL"],
        ["Java"],
        ["JavaScript", "JS"],
        ["C++"],
        ["Docker"],
        ["Kubernetes", "k8s"],
        ["AWS", "Amazon Web Services"],
        ["Node.js", "NodeJS"],
    ):
        assert item in skills
    assert any("golang" in (name.lower() for name in names) for names in skills)


def test_load_skills_ignores_blank_and_comment_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Blank lines and lines starting with # are skipped, and parts are stripped."""
    path = tmp_path / "skills.txt"
    path.write_text("# x|y\n\n A B | ab \n", encoding="utf-8")
    monkeypatch.setattr(match, "SKILLS_FILE", path)
    assert match.load_skills() == [["A B", "ab"]]


def test_every_name_finds_its_skill() -> None:
    """Each shipped name and alias finds its skill when it is the whole text."""
    skills = match.load_skills()
    for names in skills:
        for name in names:
            assert names[0].lstrip("=~") in match.find(name.lstrip("=~"), skills)


@pytest.mark.parametrize(
    "text",
    [
        "Python3",
        "3Python",
        "xPython",
        "éSQL",
        "SQLé",
        "+SQL",
        "#SQL",
        ".SQL",
        "SQL+",
        "SQL#",
        "Python.org",
        "Python.3",
        "C++11",
    ],
)
def test_boundaries_block(text: str) -> None:
    """A letter, digit, +, # or dot touching a skill blocks the match."""
    assert match.find(text, match.load_skills()) == []


@pytest.mark.parametrize(
    "text",
    ["Python.", "Python. Next", "(Python)", "my_python_app", "python-based", "PYTHON"],
)
def test_boundaries_allow(text: str) -> None:
    """Punctuation, underscores, hyphens and case differences still match."""
    assert match.find(text, match.load_skills()) == ["Python"]


def test_symbol_names() -> None:
    """Symbol-bearing skill names match at their boundaries."""
    skills = match.load_skills()
    assert match.find("C++.", skills) == ["C++"]
    assert match.find("C#/.NET", skills) == ["C#", ".NET"]
    assert match.find("Node.js and C++", skills) == ["Node.js", "C++"]


def test_no_match_inside_longer_names() -> None:
    """Java is not found inside JavaScript, and Node.js is one skill."""
    assert match.find("JavaScript, Node.js", match.load_skills()) == ["JavaScript", "Node.js"]


def test_space_matches_any_whitespace() -> None:
    """Spaces in a name match any whitespace run but not no whitespace."""
    skills = match.load_skills()
    assert match.find("amazon \r\n web\tservices", skills) == ["AWS"]
    assert match.find("AmazonWebServices", skills) == []


def test_order_and_once() -> None:
    """Skills appear once, in first-appearance order."""
    text = "k8s, JS, SQL, kubernetes, JavaScript, sql"
    assert match.find(text, match.load_skills()) == ["Kubernetes", "JavaScript", "SQL"]


def test_find_empty_text() -> None:
    """Empty text names no skills."""
    assert match.find("", match.load_skills()) == []


def test_ties_keep_file_order_and_overlaps_count() -> None:
    """Skills starting at the same position keep file order, and overlaps both count."""
    assert match.find("SQL Server", match.load_skills()) == ["SQL", "SQL Server"]


def test_percent_rounds_down(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The percentage rounds down."""
    resume = _write(tmp_path / "r.txt", "Python SQL")
    job = _write(tmp_path / "j.txt", "Python SQL Docker")
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out.splitlines()[0] == "match: 2/3 skills (66%)"


def test_output_order_follows_the_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """have and missing keep the job's order."""
    resume = _write(tmp_path / "r.txt", "Python, Docker")
    job = _write(tmp_path / "j.txt", "Docker, SQL, AWS, Python")
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "match: 2/4 skills (50%)"
    assert lines[1] == "have: Docker, Python"
    assert lines[2] == "missing: SQL, AWS"


def test_empty_lists_print_none(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An empty have or missing list prints none."""
    job = _write(tmp_path / "j.txt", "Python SQL")
    resume_all = _write(tmp_path / "r_all.txt", "Python SQL")
    code, out, _ = _run(capsys, ["match", resume_all, job])
    assert code == 0
    lines = out.splitlines()
    assert "100%" in lines[0]
    assert lines[2] == "missing: none"
    resume_none = _write(tmp_path / "r_none.txt", "nothing relevant here")
    code, out, _ = _run(capsys, ["match", resume_none, job])
    assert code == 0
    lines = out.splitlines()
    assert "0%" in lines[0]
    assert lines[1] == "have: none"


def test_empty_job_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A zero-byte job file reports no listed skills and prints the hints."""
    resume = _write(tmp_path / "r.txt", "Python")
    job = _write(tmp_path / "j.txt", "")
    code, out, err = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out == "match: no listed skills found in the job description\n"
    lines = err.splitlines()
    assert len(lines) == 3
    assert all(line.startswith("hint: ") for line in lines)


def test_empty_resume_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A zero-byte resume reports 0 of the job's skills."""
    resume = _write(tmp_path / "r.txt", "")
    job = _write(tmp_path / "j.txt", "Python")
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out.splitlines()[0] == "match: 0/1 skills (0%)"


def _make_bad(tmp_path: Path, kind: str) -> str:
    path = tmp_path / f"bad-{kind}.txt"
    if kind == "missing":
        return str(path)
    if kind == "folder":
        path.mkdir()
        return str(path)
    if kind == "nul":
        path.write_bytes(b"Python\x00")
        return str(path)
    path.write_bytes(bytes.fromhex("fffe41"))
    return str(path)


@pytest.mark.parametrize("which", ["resume", "job"])
@pytest.mark.parametrize("kind", ["missing", "folder", "nul", "bytes"])
def test_bad_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    which: str,
    kind: str,
) -> None:
    """Every unreadable kind of file fails on both arguments with exit 2 and a hint."""
    good = _write(tmp_path / "good.txt", "Python")
    bad = _make_bad(tmp_path, kind)
    argv = ["match", bad, good] if which == "resume" else ["match", good, bad]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    lines = err.splitlines()
    assert lines[0] == f"cannot read as text: {bad}"
    assert any(line.startswith("hint: ") and ".txt" in line for line in lines[1:])


def test_both_files_bad_reports_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """When both files are bad, only the resume path is reported."""
    resume = str(tmp_path / "missing-resume.txt")
    job = str(tmp_path / "missing-job.txt")
    code, out, err = _run(capsys, ["match", resume, job])
    assert code == 2
    assert out == ""
    assert resume in err
    assert job not in err


def test_bom_is_dropped(tmp_path: Path) -> None:
    """read_text drops a UTF-8 BOM."""
    path = tmp_path / "bom.txt"
    path.write_bytes(b"\xef\xbb\xbfPython")
    assert match.read_text(str(path)) == "Python"


def test_bad_file_hint_wins_over_row_hint(capsys: pytest.CaptureFixture[str]) -> None:
    """The bad-file hint comes first and is the only hint for that message."""
    hints.usage_hint("cannot read as text: J-1 is NEW; approve needs SCORED")
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert ".txt" in lines[0]
    assert "J-1" not in lines[0]


def test_agent_gets_no_hint(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """CAREER_AGENT=1 silences hints on both good and bad runs."""
    resume = _write(tmp_path / "r.txt", "Python")
    job = _write(tmp_path / "j.txt", "Python SQL")
    code_human, out_human, _ = _run(capsys, ["match", resume, job])
    monkeypatch.setenv("CAREER_AGENT", "1")
    code_agent, out_agent, err_agent = _run(capsys, ["match", resume, job])
    assert code_human == code_agent == 0
    assert out_agent == out_human
    assert err_agent == ""
    missing = str(tmp_path / "missing.txt")
    code_bad, out_bad, err_bad = _run(capsys, ["match", missing, job])
    assert code_bad == 2
    assert out_bad == ""
    assert err_bad == f"cannot read as text: {missing}\n"


def test_result_hints(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A good run prints the three result hints."""
    resume = _write(tmp_path / "r.txt", "Python")
    job = _write(tmp_path / "j.txt", "Python SQL")
    code, _, err = _run(capsys, ["match", resume, job])
    assert code == 0
    lines = err.splitlines()
    assert all(line.startswith("hint: ") for line in lines)
    joined = "\n".join(lines)
    assert "does not measure" in joined
    assert "only if you really have it" in joined
    assert "career init" in joined


def test_resume_text_is_never_printed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Words from the resume never reach stdout or stderr."""
    resume = _write(tmp_path / "r.txt", "Jane Roe zz-secret Python")
    job = _write(tmp_path / "j.txt", "Python")
    code, out, err = _run(capsys, ["match", resume, job])
    assert code == 0
    assert "Jane" not in out and "zz-secret" not in out
    assert "Jane" not in err and "zz-secret" not in err


@pytest.mark.parametrize("mode", ["before", "after", "env"])
def test_workspace_is_ignored_and_untouched(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """match ignores the workspace and leaves its files untouched."""
    resume = _write(tmp_path / "r.txt", "Python")
    job = _write(tmp_path / "j.txt", "Python SQL")
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "x.tmp").write_bytes(b"keep me")
    if mode == "before":
        argv = ["--workspace", str(ws), "match", resume, job]
    elif mode == "after":
        argv = ["match", resume, job, "--workspace", str(ws)]
    else:
        monkeypatch.setenv("CAREER_WORKSPACE", str(ws))
        argv = ["match", resume, job]
    code, _, _ = _run(capsys, argv)
    assert code == 0
    assert sorted(path.name for path in ws.iterdir()) == ["x.tmp"]
    assert (ws / "x.tmp").read_bytes() == b"keep me"


def test_match_needs_two_files(capsys: pytest.CaptureFixture[str]) -> None:
    """match needs a resume and a job path."""
    for argv in (["match"], ["match", "r.txt"]):
        code, out, err = _run(capsys, argv)
        assert code == 2
        assert out == ""
        assert "career match <resume> <job>" in err


def test_match_rejects_extra_argument(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """match accepts exactly two file arguments."""
    resume = _write(tmp_path / "r.txt", "Python")
    job = _write(tmp_path / "j.txt", "Python")
    with pytest.raises(SystemExit) as exc:
        main(["match", resume, job, "extra"])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


def test_help_shows_match() -> None:
    """The help lists career match under Start here."""
    text = _parser().format_help()
    assert text.index("career match") > text.index("Start here:")
