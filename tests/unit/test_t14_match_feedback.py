"""Unit tests for the UC-20 feedback link hint (T14)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import NetError, net
from career.__main__ import main

FEEDBACK_URL = "https://github.com/yu444/career-match/issues"
LINE = (
    "hint: a skill missed or wrong? Tell us at https://github.com/yu444/career-match/issues "
    "(a public page: do not paste your resume there)"
)
RESUME_TEXT = "Built Python services with SQL and docker."
NORMAL_JOB_TEXT = "We need Python, SQL, Docker, Kubernetes and AWS."
NO_SKILLS_JOB_TEXT = "We want a friendly person."
NORMAL_OUT = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"
NO_SKILLS_OUT = "match: no listed skills found in the job description\n"
DEMO_OUT = "match: 4/7 skills (57%)\nhave: Python, SQL, Docker, Git\nmissing: Kubernetes, AWS, React.js\n"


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


def _result_case(tmp_path: Path, case: str) -> tuple[list[str], str]:
    """Return the argv and expected stdout for one of the three result cases."""
    if case == "demo":
        return ["match", "--demo"], DEMO_OUT
    resume = _write(tmp_path / "r.txt", RESUME_TEXT)
    job_text = NO_SKILLS_JOB_TEXT if case == "no skills" else NORMAL_JOB_TEXT
    expected = NO_SKILLS_OUT if case == "no skills" else NORMAL_OUT
    job = _write(tmp_path / "j.txt", job_text)
    return ["match", resume, job], expected


@pytest.mark.parametrize("case", ["normal", "no skills", "demo"])
def test_feedback_line_after_every_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """Every result prints the feedback line once and still ends with career init."""
    argv, _ = _result_case(tmp_path, case)
    code, _, err = _run(capsys, argv)
    assert code == 0
    lines = err.splitlines()
    assert lines.count(LINE) == 1
    assert err.count(FEEDBACK_URL) == 1
    assert "career init" in lines[-1]


@pytest.mark.parametrize("case", ["normal", "no skills", "demo"])
def test_feedback_line_not_on_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """Stdout is exactly the result text, with no feedback line."""
    argv, expected = _result_case(tmp_path, case)
    code, out, _ = _run(capsys, argv)
    assert code == 0
    assert out == expected


@pytest.mark.parametrize("case", ["normal", "no skills", "demo"])
def test_agent_gets_no_feedback_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    """Without CAREER_AGENT the person sees the line; with CAREER_AGENT=1 the agent gets no hint."""
    argv, _ = _result_case(tmp_path, case)
    code_human, out_human, err_human = _run(capsys, argv)
    assert code_human == 0
    assert LINE in err_human.splitlines()
    monkeypatch.setenv("CAREER_AGENT", "1")
    code_agent, out_agent, err_agent = _run(capsys, argv)
    assert code_agent == 0
    assert out_agent == out_human
    assert err_agent == ""


@pytest.mark.parametrize(
    "case",
    ["none", "one file", "demo with file", "missing resume", "missing job", "docx resume", "docx job"],
)
def test_no_feedback_line_without_a_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """A usage error or an unreadable file never prints the feedback link."""
    resume = _write(tmp_path / "r.txt", RESUME_TEXT)
    job = _write(tmp_path / "j.txt", NORMAL_JOB_TEXT)
    if case == "none":
        argv = ["match"]
    elif case == "one file":
        argv = ["match", resume]
    elif case == "demo with file":
        argv = ["match", "--demo", resume]
    elif case == "missing resume":
        argv = ["match", str(tmp_path / "missing-r.txt"), job]
    elif case == "missing job":
        argv = ["match", resume, str(tmp_path / "missing-j.txt")]
    elif case == "docx resume":
        argv = ["match", _write(tmp_path / "r.docx", RESUME_TEXT), job]
    else:
        argv = ["match", resume, _write(tmp_path / "j.docx", NORMAL_JOB_TEXT)]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    assert "career-match/issues" not in err


def test_feedback_link_is_never_fetched(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The feedback link is printed only; net.fetch refuses it and nothing fetches it."""
    monkeypatch.delenv("CAREER_FETCH_BASE", raising=False)
    calls: list[str] = []

    def recorder(url: str, timeout: float) -> bytes:
        calls.append(url)
        return b""

    monkeypatch.setattr(net, "_open", recorder)
    code, _, _ = _run(capsys, ["match", "--demo"])
    assert code == 0
    with pytest.raises(NetError):
        net.fetch(FEEDBACK_URL)
    assert calls == []
