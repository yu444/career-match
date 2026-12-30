"""Unit tests for UC-20 career match --demo (TC-192, TC-193)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from career import match, pii
from career.__main__ import _parser, main

ROOT = Path(__file__).resolve().parents[2]
DEMO_RESUME_TEXT = "Built Python services with SQL, shipped them with Docker and use Git daily.\n"
DEMO_JOB_TEXT = "We need Python, SQL, Docker, Kubernetes, AWS, React and Git.\n"
RESULT = "match: 4/7 skills (57%)\nhave: Python, SQL, Docker, Git\nmissing: Kubernetes, AWS, React.js\n"
DEMO_TAKES_NO_FILES = "match --demo takes no files. For your own files: career match <resume> <job>\n"
NEEDS_TWO_FILES = (
    "match needs two files: career match <resume> <job>. "
    "To paste the texts instead: career match --paste. To see a sample: career match --demo\n"
)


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


def test_demo_files_hold_the_spec_text() -> None:
    """The sample files hold exactly the UC-20 sentences, each ending with one newline."""
    assert match.DEMO_RESUME.read_bytes() == DEMO_RESUME_TEXT.encode("utf-8")
    assert match.DEMO_JOB.read_bytes() == DEMO_JOB_TEXT.encode("utf-8")


def test_demo_files_hold_no_contact_details() -> None:
    """Neither sample file contains personal contact details."""
    assert pii.scan(match.DEMO_RESUME.read_text(encoding="utf-8")) == []
    assert pii.scan(match.DEMO_JOB.read_text(encoding="utf-8")) == []


def test_demo_files_are_packaged() -> None:
    """Both sample files are listed in the package data."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    data = pyproject["tool"]["setuptools"]["package-data"]["career"]
    for name in ("demo_resume.txt", "demo_job.txt", "skills.txt", "slop_words.txt"):
        assert name in data


def test_demo_result(capsys: pytest.CaptureFixture[str]) -> None:
    """match --demo prints the three-line sample result."""
    code, out, _ = _run(capsys, ["match", "--demo"])
    assert code == 0
    assert out == RESULT


def test_demo_hints(capsys: pytest.CaptureFixture[str]) -> None:
    """match --demo prints five hints, the first about the sample and the last about career init."""
    code, _, err = _run(capsys, ["match", "--demo"])
    assert code == 0
    lines = err.splitlines()
    assert len(lines) == 5
    assert all(line.startswith("hint: ") for line in lines)
    assert "sample data" in lines[0]
    assert "career match <resume> <job>" in lines[0]
    assert "career init" in lines[-1]


def test_demo_for_an_agent(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """CAREER_AGENT=1 keeps stdout and silences stderr."""
    monkeypatch.setenv("CAREER_AGENT", "1")
    code, out, err = _run(capsys, ["match", "--demo"])
    assert code == 0
    assert out == RESULT
    assert err == ""


def test_demo_ignores_the_current_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sample files in the current folder are not read."""
    _write(tmp_path / "demo_resume.txt", "Java")
    _write(tmp_path / "demo_job.txt", "Java")
    monkeypatch.chdir(tmp_path)
    code, out, _ = _run(capsys, ["match", "--demo"])
    assert code == 0
    assert out == RESULT


@pytest.mark.parametrize("mode", ["before", "after", "env"])
def test_demo_ignores_the_workspace(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """match --demo ignores the workspace and leaves its files untouched."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "x.tmp").write_bytes(b"keep me")
    if mode == "before":
        argv = ["--workspace", str(ws), "match", "--demo"]
    elif mode == "after":
        argv = ["match", "--demo", "--workspace", str(ws)]
    else:
        monkeypatch.setenv("CAREER_WORKSPACE", str(ws))
        argv = ["match", "--demo"]
    code, out, _ = _run(capsys, argv)
    assert code == 0
    assert out == RESULT
    assert sorted(path.name for path in ws.iterdir()) == ["x.tmp"]
    assert (ws / "x.tmp").read_bytes() == b"keep me"


@pytest.mark.parametrize(
    "template",
    [
        ["--demo", "{r}"],
        ["{r}", "--demo"],
        ["--demo", "{r}", "{j}"],
        ["{r}", "--demo", "{j}"],
        ["{r}", "{j}", "--demo"],
        ["--demo", ""],
        ["--demo", "missing.txt"],
    ],
)
def test_demo_with_files_is_an_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    template: list[str],
) -> None:
    """--demo with any file argument is a usage error."""
    r = _write(tmp_path / "r.txt", "Python")
    j = _write(tmp_path / "j.txt", "Python SQL")
    argv = ["match", *(part.format(r=r, j=j) for part in template)]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    assert err == DEMO_TAKES_NO_FILES


@pytest.mark.parametrize("agent", [False, True])
@pytest.mark.parametrize("kind", ["none", "one"])
def test_missing_files_is_an_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    agent: bool,
    kind: str,
) -> None:
    """match with fewer than two files is a usage error, also for an agent."""
    if agent:
        monkeypatch.setenv("CAREER_AGENT", "1")
    r = _write(tmp_path / "r.txt", "Python")
    argv = ["match"] if kind == "none" else ["match", r]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    assert err == NEEDS_TWO_FILES


def test_empty_path_is_a_given_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An empty string is a given file path, not a missing argument."""
    j = _write(tmp_path / "j.txt", "Python")
    code, out, err = _run(capsys, ["match", "", j])
    assert code == 2
    assert out == ""
    assert err.startswith("cannot read as text: ")


def test_own_files_give_no_demo_hint(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A normal match run prints four hints and no sample-data hint."""
    r = _write(tmp_path / "r.txt", "Python")
    j = _write(tmp_path / "j.txt", "Python SQL")
    code, _, err = _run(capsys, ["match", r, j])
    assert code == 0
    lines = err.splitlines()
    assert len(lines) == 4
    assert all(line.startswith("hint: ") for line in lines)
    assert "sample data" not in err


def test_files_around_an_option_still_work(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """File arguments separated by --workspace still work."""
    r = _write(tmp_path / "r.txt", "Python")
    j = _write(tmp_path / "j.txt", "Python SQL")
    ws = tmp_path / "ws"
    ws.mkdir()
    code_plain, out_plain, _ = _run(capsys, ["match", r, j])
    code_option, out_option, _ = _run(capsys, ["match", r, "--workspace", str(ws), j])
    assert code_plain == 0
    assert code_option == 0
    assert out_option == out_plain


def test_help_shows_demo() -> None:
    """The single career match line in the help shows both forms."""
    text = _parser().format_help()
    lines = [line for line in text.splitlines() if line.startswith("  career match")]
    assert len(lines) == 1
    assert "career match <resume> <job>" in lines[0]
    assert "career match --demo" in lines[0]
