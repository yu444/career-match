"""Unit tests for career.hints: every routing line has a hint, and agents get none."""

from __future__ import annotations

import pytest

from career import hints

NEXT_LINES = [
    "onboarding",
    "roadmap",
    "market-research",
    "import career import",
    "score 03_opportunities.csv",
    "draft outputs/J-1/",
    "prepare-application outputs/J-1/",
    "interview-prep 05_interview_prep.md",
    "offer-prep 05_interview_prep.md",
    "feedback-review 06_feedback_log.md",
    "WAIT gate-1 career gate status",
    "WAIT gate-2 career check draft J-1",
    "WAIT gate-3 career applied J-1",
    "idle",
]


@pytest.mark.parametrize("line", NEXT_LINES)
def test_every_next_line_has_a_hint(
    line: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    hints.next_hint(line)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("hint: ") and captured.err.count("\n") == 1


def test_next_lines_match_the_router() -> None:
    """Every action route.py can return is in NEXT_LINES (diff the two lists)."""
    import inspect
    import re

    from career import route

    source = inspect.getsource(route.next_action)
    returned = {match.split()[0] for match in re.findall(r'return f?"([^"{]+)', source)}
    assert returned == {line.split()[0] for line in NEXT_LINES}


def test_agent_gets_no_hint(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("CAREER_AGENT", "1")
    hints.next_hint("onboarding")
    hints.gate_hint([])
    hints.hint("x")
    assert capsys.readouterr().err == ""


def test_gate_hint_only_names_what_is_listed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    hints.gate_hint(["gate-2 J-2"])
    err = capsys.readouterr().err
    assert "career verify <id>" in err
    assert "approve" not in err and "applied" not in err
