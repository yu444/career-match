"""Checks on ``prompts/orchestrator.md`` (guide §5, TC-154)."""

from __future__ import annotations

from pathlib import Path

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "orchestrator.md"


def text() -> str:
    return PROMPT.read_text(encoding="utf-8")


def test_tc154_prompt_rules() -> None:
    """TC-154 The prompt carries the v2 §6 rules and the three gates."""
    body = text()
    for needle in (
        "No Fabrication",
        "Anti-Slop",
        "ToS & Privacy",
        "Gate 1",
        "Gate 2",
        "Gate 3",
        "04_master_evidence.md",
    ):
        assert needle in body, needle


def test_prompt_routing_table() -> None:
    """The prompt lists every UC-02 output line keyword."""
    body = text()
    for needle in (
        "onboarding",
        "roadmap",
        "market-research",
        "career import",
        "score 03_opportunities.csv",
        "draft outputs/<id>/",
        "prepare-application",
        "interview-prep",
        "offer-prep",
        "feedback-review",
        "WAIT gate-1",
        "WAIT gate-2",
        "WAIT gate-3",
        "idle",
    ):
        assert needle in body, needle


def test_prompt_agent_env() -> None:
    """The prompt tells the agent to set ``CAREER_AGENT=1`` in both shells."""
    body = text()
    assert "CAREER_AGENT=1" in body
    assert "$env:CAREER_AGENT='1'" in body


def test_prompt_forbids_human_commands() -> None:
    """A single ``Never run`` line names each human-only command in backticks."""
    lines = [line for line in text().splitlines() if "Never run" in line]
    assert lines, "no Never run line"
    joined = "\n".join(lines)
    for command in ("approve", "verify", "final", "applied", "status"):
        assert f"`{command}`" in joined, command


def test_prompt_not_placeholder() -> None:
    """The scaffold placeholder text is gone."""
    body = text()
    assert "scaffold placeholder" not in body
    assert "Do not treat this placeholder as complete" not in body
