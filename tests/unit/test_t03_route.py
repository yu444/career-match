"""Unit tests for :mod:`career.route` (guide §5)."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from career import checks, commands, csvdb, route
from career import ws as ws_mod

TODAY = date(2026, 12, 7)

BASELINE = {
    "Skills": "Python, SQL",
    "Values": "Learning",
    "Work style": "Structured",
    "Constraints": "Singapore",
    "Current compensation": "SGD 120000-150000",
    "Target compensation": "SGD 150000-180000",
    "Market comparison": "Market pays more",
    "Skill gaps": "System design",
    "SWOT": "Strong delivery",
}
ROADMAP = {
    "Trajectory": "Linear Progression",
    "90-day plan": "Ship a project",
    "1-2 year plan": "Lead a team",
    "Upskilling": "System design course",
    "Portfolio": "Public repo",
}
EVIDENCE = (
    "# Master evidence\n"
    "\n"
    "- E-001 [public] Cut build time from 40 min to 12 min\n"
    "- E-002 [public] Built a risk dashboard used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)


def research(
    date_line: str | None = "Last refreshed: 2026-12-01",
    sections: tuple[str, ...] = checks.RESEARCH_SECTIONS,
) -> str:
    lines = ["# Market research", ""]
    if date_line is not None:
        lines.extend([date_line, ""])
    for name in sections:
        lines.extend([f"## {name}", ""])
        if name == "Compensation benchmarks":
            lines.extend(["- Data Engineer SGD 140000-170000 https://salaries.example/de", ""])
        elif name == "Target companies":
            lines.extend(["| company | vendor | token |", "|---|---|---|", "| Acme | greenhouse | acme |", ""])
        else:
            lines.extend(["Data.", ""])
    return "\n".join(lines) + "\n"


def state_text(omit_section: str | None = None, empty_roadmap: bool = False) -> str:
    lines = ["# State and roadmap", ""]
    for section, entries in (("Baseline", BASELINE), ("Roadmap", ROADMAP)):
        if section == omit_section:
            continue
        lines.extend([f"## {section}", ""])
        if section == "Roadmap" and empty_roadmap:
            lines.extend(["<!-- empty -->", ""])
            continue
        for name, body in entries.items():
            lines.extend([f"### {name}", "", body, ""])
    return "\n".join(lines)


def row(**changes: str) -> dict[str, str]:
    data = {
        "id": "j1",
        "company": "Acme",
        "title": "Data Engineer",
        "source": "",
        "url": "",
        "skill_match": "4",
        "skill_reason": "Good Python fit",
        "scope_alignment": "3",
        "scope_reason": "Similar scope",
        "compensation": "2",
        "compensation_reason": "Below target",
        "growth": "4",
        "growth_reason": "Strong growth",
        "status": "SCORED",
        "updated": "2026-12-07",
    }
    data.update(changes)
    return data


def write(ws: Path, name: str, text: str) -> None:
    ws_mod.atomic_write(ws / name, text)


def filled(base: Path) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    write(ws, "01_state_and_roadmap.md", state_text())
    write(ws, "04_master_evidence.md", EVIDENCE)
    write(ws, "02_market_research.md", research())
    csvdb.write_rows(ws, [row()])
    return ws


def add_feedback(ws: Path, dates: list[str], event: str = "applied") -> None:
    path = ws / "06_feedback_log.md"
    text = path.read_text(encoding="utf-8")
    lines = [f"| {day} | j1 | {event} | |" for day in dates]
    ws_mod.atomic_write(path, text + "\n".join(lines) + "\n")


def add_review(ws: Path, day: str) -> None:
    path = ws / "06_feedback_log.md"
    text = path.read_text(encoding="utf-8")
    ws_mod.atomic_write(path, text + f"## Review {day}\n")


def dates(start: date, count: int) -> list[str]:
    return [(start + timedelta(days=index)).isoformat() for index in range(count)]


def snapshot(ws: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.relative_to(ws).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(ws.rglob("*"))
        if path.is_file()
    }


def test_empty_baseline(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "01_state_and_roadmap.md", commands.TEMPLATES["01_state_and_roadmap.md"])
    assert route.next_action(ws, TODAY) == "onboarding"


def test_missing_baseline_heading(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "01_state_and_roadmap.md", state_text(omit_section="Baseline"))
    assert route.next_action(ws, TODAY) == "onboarding"


def test_no_evidence_bullet(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "04_master_evidence.md", "# Master evidence\n\nProse only.\n")
    assert route.next_action(ws, TODAY) == "onboarding"


def test_invalid_evidence_line_only(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "04_master_evidence.md", "# Master evidence\n\n- E-1 [public] x\n")
    assert route.next_action(ws, TODAY) == "onboarding"


def test_empty_roadmap(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "01_state_and_roadmap.md", state_text(empty_roadmap=True))
    assert route.next_action(ws, TODAY) == "roadmap"


def test_missing_roadmap_heading(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "01_state_and_roadmap.md", state_text(omit_section="Roadmap"))
    assert route.next_action(ws, TODAY) == "roadmap"


def test_research_flag(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    assert route.next_action(ws, TODAY, research=True) == "market-research"


def test_stale_30_ok_31_research(tmp_path: Path) -> None:
    fresh = filled(tmp_path / "30")
    write(fresh, "02_market_research.md", research(date_line="Last refreshed: 2026-11-07"))
    assert route.next_action(fresh, TODAY) == "WAIT gate-1 career gate status"

    stale = filled(tmp_path / "31")
    write(stale, "02_market_research.md", research(date_line="Last refreshed: 2026-11-06"))
    assert route.next_action(stale, TODAY) == "market-research"


def test_missing_date_research(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    write(ws, "02_market_research.md", research(date_line=None))
    assert route.next_action(ws, TODAY) == "market-research"


def test_missing_section_not_research(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    sections = tuple(name for name in checks.RESEARCH_SECTIONS if name != "Skill demand")
    write(ws, "02_market_research.md", research(sections=sections))
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_onboarding_beats_empty_roadmap(tmp_path: Path) -> None:
    """First match wins: an empty Baseline routes to onboarding, not roadmap."""
    ws = filled(tmp_path)
    write(
        ws,
        "01_state_and_roadmap.md",
        "# State and roadmap\n\n## Baseline\n<!-- empty -->\n\n## Roadmap\n<!-- empty -->\n",
    )
    assert route.next_action(ws, TODAY) == "onboarding"


def test_research_beats_import(tmp_path: Path) -> None:
    """Rule 3 (research) is evaluated before rule 4 (import)."""
    ws = filled(tmp_path)
    (ws / "inbox" / "jds" / "a.md").write_text("", encoding="utf-8")
    csvdb.write_rows(ws, [row(status="NEW")])
    assert route.next_action(ws, TODAY, research=True) == "market-research"


def test_unimported_beats_new(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    (ws / "inbox" / "jds" / "a.md").write_text("", encoding="utf-8")
    csvdb.write_rows(ws, [row(status="NEW")])
    assert route.next_action(ws, TODAY) == "import career import"


def test_imported_file_no_rule(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    (ws / "inbox" / "jds" / "j1.md").write_text("", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_collision_numbering(tmp_path: Path) -> None:
    missing = filled(tmp_path / "missing")
    (missing / "inbox" / "jds" / "foo-bar.md").write_text("", encoding="utf-8")
    (missing / "inbox" / "jds" / "foo-bar.txt").write_text("", encoding="utf-8")
    csvdb.write_rows(missing, [row(id="foo-bar", status="APPLIED"), row()])
    assert route.next_action(missing, TODAY) == "import career import"

    both = filled(tmp_path / "both")
    (both / "inbox" / "jds" / "foo-bar.md").write_text("", encoding="utf-8")
    (both / "inbox" / "jds" / "foo-bar.txt").write_text("", encoding="utf-8")
    csvdb.write_rows(both, [row(id="foo-bar", status="APPLIED"), row(id="foo-bar-2", status="APPLIED"), row()])
    assert route.next_action(both, TODAY) == "WAIT gate-1 career gate status"


def test_slugged_stem(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    (ws / "inbox" / "jds" / "Foo Bar.MD").write_text("", encoding="utf-8")
    csvdb.write_rows(ws, [row(id="foo-bar", status="APPLIED"), row()])
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_unsupported_format_ignored(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    (ws / "inbox" / "jds" / "x.pdf").write_text("", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_nested_inbox_file_ignored(tmp_path: Path) -> None:
    """Only regular files directly in inbox/jds/ are importable."""
    ws = filled(tmp_path)
    nested = ws / "inbox" / "jds" / "nested"
    nested.mkdir()
    (nested / "a.md").write_text("", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_new_row(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="NEW")])
    assert route.next_action(ws, TODAY) == "score 03_opportunities.csv"


def test_approved_no_draft(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="APPROVED")])
    assert route.next_action(ws, TODAY) == "draft outputs/j1/"


def test_verified_no_notes(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="VERIFIED")])
    assert route.next_action(ws, TODAY) == "prepare-application outputs/j1/"


def test_interview_no_dossier(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="INTERVIEW")])
    assert route.next_action(ws, TODAY) == "interview-prep 05_interview_prep.md"


def test_interview_with_dossier(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="INTERVIEW")])
    write(ws, "05_interview_prep.md", "# Interview prep\n\n## Dossier j1\n")
    assert route.next_action(ws, TODAY) == "idle"


def test_dossier_in_comment_counts_missing(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="INTERVIEW")])
    write(ws, "05_interview_prep.md", "# Interview prep\n\n<!-- ## Dossier j1 -->\n")
    assert route.next_action(ws, TODAY) == "interview-prep 05_interview_prep.md"


def test_offer_no_section(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="OFFER")])
    assert route.next_action(ws, TODAY) == "offer-prep 05_interview_prep.md"


def test_offer_with_section(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="OFFER")])
    write(ws, "05_interview_prep.md", "# Interview prep\n\n## Offer j1\n")
    assert route.next_action(ws, TODAY) == "idle"


def test_feedback_14_15(tmp_path: Path) -> None:
    fourteen = filled(tmp_path / "14")
    add_feedback(fourteen, dates(date(2026, 11, 1), 14))
    assert route.next_action(fourteen, TODAY) == "WAIT gate-1 career gate status"

    fifteen = filled(tmp_path / "15")
    add_feedback(fifteen, dates(date(2026, 11, 1), 15))
    assert route.next_action(fifteen, TODAY) == "feedback-review 06_feedback_log.md"


def test_feedback_after_review(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_feedback(ws, dates(date(2026, 11, 1), 15))
    add_review(ws, "2026-11-30")
    add_feedback(ws, dates(date(2026, 12, 1), 5))
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_feedback_same_day_as_review_not_after(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_review(ws, "2026-11-30")
    add_feedback(ws, ["2026-11-30"] * 15)
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_feedback_latest_review_wins(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_review(ws, "2026-10-01")
    add_review(ws, "2026-11-30")
    add_feedback(ws, dates(date(2026, 11, 1), 15))
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_loop_finished_after_review(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_review(ws, "2026-11-30")
    add_feedback(ws, ["2026-12-02"], event="loop-finished")
    assert route.next_action(ws, TODAY) == "feedback-review 06_feedback_log.md"


def test_loop_finished_before_review(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_review(ws, "2026-11-30")
    add_feedback(ws, ["2026-11-01"], event="loop-finished")
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_feedback_bad_date_ignored(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_feedback(ws, ["yesterday"] * 15)
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_applied_rows_not_distinct(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    add_feedback(ws, dates(date(2026, 11, 1), 15))
    assert route.next_action(ws, TODAY) == "feedback-review 06_feedback_log.md"


def test_scored(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    assert route.next_action(ws, TODAY) == "WAIT gate-1 career gate status"


def test_approved_with_draft(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="APPROVED")])
    (ws / "outputs" / "j1").mkdir()
    (ws / "outputs" / "j1" / "resume.md").write_text("draft\n", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "WAIT gate-2 career check draft j1"


def test_verified_with_notes(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="VERIFIED")])
    (ws / "outputs" / "j1").mkdir()
    (ws / "outputs" / "j1" / "application_notes.md").write_text("notes\n", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "WAIT gate-3 career applied j1"


def test_applied_idle(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="APPLIED")])
    assert route.next_action(ws, TODAY) == "idle"


def test_rejected_idle(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(status="REJECTED")])
    assert route.next_action(ws, TODAY) == "idle"


def test_work_before_wait(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(id="j1", status="SCORED"), row(id="j2", status="NEW")])
    assert route.next_action(ws, TODAY) == "score 03_opportunities.csv"


def test_first_row_wins(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    csvdb.write_rows(ws, [row(id="j1", status="APPROVED"), row(id="j2", status="APPROVED")])
    (ws / "outputs" / "j1").mkdir()
    (ws / "outputs" / "j1" / "resume.md").write_text("draft\n", encoding="utf-8")
    assert route.next_action(ws, TODAY) == "draft outputs/j2/"


def test_writes_nothing(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    before = snapshot(ws)
    route.next_action(ws, TODAY)
    assert snapshot(ws) == before


def test_cmd_next_prints_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands.clock, "today", lambda: TODAY)
    ws = filled(tmp_path)
    capsys.readouterr()
    assert commands.cmd_next(ws, False) == 0
    assert capsys.readouterr().out == "WAIT gate-1 career gate status\n"


def test_cmd_next_research_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands.clock, "today", lambda: TODAY)
    ws = filled(tmp_path)
    capsys.readouterr()
    assert commands.cmd_next(ws, True) == 0
    assert capsys.readouterr().out == "market-research\n"
