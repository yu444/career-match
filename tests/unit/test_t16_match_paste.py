"""Unit tests for UC-20 career match --paste (TC-203, TC-204)."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

from career.__main__ import main

RESUME = b"Built Python services\n\nwith SQL\n\nand docker.\n"
JOB = b"We need Python, SQL,\n\nDocker, Kubernetes\n\nand AWS.\n"
FULL = RESUME + b"END\n" + JOB + b"END\n"
RESULT = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"
PROMPTS = (
    "Paste your resume, then type END on its own line:\n"
    "Paste the job description, then type END on its own line:\n"
)
NO_PASTE_RESUME = "nothing was pasted: resume\n"
NO_PASTE_JOB = "nothing was pasted: job description\n"
PASTE_ALONE = "match --paste takes no files and no --demo. Use it alone: career match --paste\n"
NO_SKILLS = "match: no listed skills found in the job description\n"
BOM = b"\xef\xbb\xbf"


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


def _stdin(monkeypatch: pytest.MonkeyPatch, data: bytes) -> None:
    """Set standard input from bytes, imitating a Windows pipe with the cp1252 code page."""
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(data), encoding="cp1252"))


def test_paste_equals_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pasting both texts gives the same result as two files with the same texts."""
    _stdin(monkeypatch, FULL)
    code_paste, out_paste, err_paste = _run(capsys, ["match", "--paste"])
    r = _write(tmp_path / "r.txt", RESUME.decode("utf-8"))
    j = _write(tmp_path / "j.txt", JOB.decode("utf-8"))
    code_files, out_files, err_files = _run(capsys, ["match", r, j])
    assert code_paste == 0
    assert code_files == 0
    assert out_paste == RESULT
    assert out_files == RESULT
    assert err_paste == PROMPTS + err_files


@pytest.mark.parametrize("end", [b"END", b"end ", b"  End", b"\tEND\t"])
def test_end_line_forms(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    end: bytes,
) -> None:
    """Any capitalisation or spacing of END alone on its line ends the text."""
    _stdin(monkeypatch, RESUME + end + b"\n" + JOB + end + b"\n")
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT


@pytest.mark.parametrize("line", [b"END of year", b"WEEKEND", b"END."])
def test_end_inside_a_line_is_text(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    line: bytes,
) -> None:
    """A line that only contains END is not an end line."""
    _stdin(monkeypatch, b"Python\n" + line + b"\nSQL\n" + b"END\n" + b"Python SQL\n" + b"END\n")
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out.startswith("match: 2/2 skills (100%)")


@pytest.mark.parametrize("data", [RESUME + b"END\n" + JOB, RESUME + b"END\n" + JOB[:-1]])
def test_no_final_end(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    data: bytes,
) -> None:
    """Input that ends without a final END ends the job text there."""
    _stdin(monkeypatch, data)
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT


def test_windows_line_ends(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """CRLF line ends give the same result as LF."""
    _stdin(monkeypatch, FULL.replace(b"\n", b"\r\n"))
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT


def test_leading_bom(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A leading BOM is dropped, so it neither joins the text nor hides the first END."""
    _stdin(monkeypatch, BOM + FULL)
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT
    _stdin(monkeypatch, BOM + b"END\n" + JOB)
    code, out, err = _run(capsys, ["match", "--paste"])
    assert code == 2
    assert out == ""
    assert "nothing was pasted: resume" in err


def test_input_is_utf8(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Piped input is read as UTF-8, not the Windows code page."""
    text = b"\xe2\x80\x9cPython\xe2\x80\x9d\n"
    _stdin(monkeypatch, text + b"END\n" + text + b"END\n")
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out.startswith("match: 1/1 skills (100%)")


@pytest.mark.parametrize("where", ["resume", "job"])
def test_undecodable_bytes_are_replaced(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    where: str,
) -> None:
    """Undecodable bytes are replaced and the match goes on."""
    bad = b"\xff\xfe\x81 "
    if where == "resume":
        data = bad + RESUME + b"END\n" + JOB + b"END\n"
    else:
        data = RESUME + b"END\n" + bad + JOB + b"END\n"
    _stdin(monkeypatch, data)
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT


@pytest.mark.parametrize(
    "data",
    [b"", b"END\n" + JOB, b" \n\t\n" + b"END\n" + JOB],
    ids=["empty input", "end then job", "whitespace then end"],
)
def test_empty_resume(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    data: bytes,
) -> None:
    """An empty resume fails at once with exit 2 and the job is not asked for."""
    _stdin(monkeypatch, data)
    code, out, err = _run(capsys, ["match", "--paste"])
    assert code == 2
    assert out == ""
    assert err == "Paste your resume, then type END on its own line:\n" + NO_PASTE_RESUME


@pytest.mark.parametrize(
    "data",
    [RESUME, RESUME + b"END\n", RESUME + b"END\n" + b"END\n", RESUME + b"END\n" + b"\n \n\t\n"],
    ids=["no end", "end only", "two ends", "blank lines"],
)
def test_empty_job(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    data: bytes,
) -> None:
    """An empty job description fails with exit 2."""
    _stdin(monkeypatch, data)
    code, out, err = _run(capsys, ["match", "--paste"])
    assert code == 2
    assert out == ""
    assert err == PROMPTS + NO_PASTE_JOB


def test_text_after_second_end_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Input after the second END is not read."""
    _stdin(monkeypatch, FULL + b"Java\n")
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT


def test_no_listed_skills(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A job that names no listed skill prints the no-skills line and exits 0."""
    _stdin(monkeypatch, RESUME + b"END\n" + b"We want a friendly person.\n" + b"END\n")
    code, out, _ = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == NO_SKILLS


def test_agent_keeps_prompts(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CAREER_AGENT=1 silences hints but keeps the paste prompts."""
    monkeypatch.setenv("CAREER_AGENT", "1")
    _stdin(monkeypatch, FULL)
    code, out, err = _run(capsys, ["match", "--paste"])
    assert code == 0
    assert out == RESULT
    assert err == PROMPTS


@pytest.mark.parametrize(
    "template",
    [
        ["--paste", "r"],
        ["r", "--paste"],
        ["--paste", "r", "j"],
        ["--paste", ""],
        ["--paste", "--demo"],
        ["--paste", "--demo", "r"],
    ],
)
def test_paste_takes_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    template: list[str],
) -> None:
    """--paste with any file or --demo is a usage error that never reads stdin."""
    _stdin(monkeypatch, FULL)
    argv = ["match", *template]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    assert err == PASTE_ALONE
    assert sys.stdin.buffer.tell() == 0


def test_paste_writes_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pasting writes nothing to the workspace or the current folder."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "x.tmp").write_bytes(b"keep me")
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    _stdin(monkeypatch, FULL)
    code, out, _ = _run(capsys, ["--workspace", str(ws), "match", "--paste"])
    assert code == 0
    assert out == RESULT
    assert (ws / "x.tmp").read_bytes() == b"keep me"
    assert sorted(path.name for path in ws.iterdir()) == ["x.tmp"]
    assert list(empty.iterdir()) == []


def test_match_help_names_paste(capsys: pytest.CaptureFixture[str]) -> None:
    """match --help lists --paste."""
    with pytest.raises(SystemExit) as exc:
        main(["match", "--help"])
    assert exc.value.code == 0
    assert "--paste" in capsys.readouterr().out
