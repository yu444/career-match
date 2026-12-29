"""UAT for T03: `career next`, `career check research` and `career targets` as real subprocesses."""

from __future__ import annotations

import datetime
import os
import subprocess
import sys
from pathlib import Path

HEADER = (
    "id,company,title,source,url,skill_match,skill_reason,scope_alignment,scope_reason,"
    "compensation,compensation_reason,growth,growth_reason,status,updated"
)
BASELINE = {
    "Skills": "Python, SQL",
    "Values": "Learning",
    "Work style": "Remote-first",
    "Constraints": "Singapore only",
    "Current compensation": "SGD 120000-150000",
    "Target compensation": "SGD 150000-180000",
    "Market comparison": "At median",
    "Skill gaps": "Spark",
    "SWOT": "Strong delivery",
}
ROADMAP = {
    "Trajectory": "Linear Progression",
    "90-day plan": "Ship a portfolio project",
    "1-2 year plan": "Senior data engineer",
    "Upskilling": "Spark course",
    "Portfolio": "Pipeline demo",
}
EVIDENCE = (
    "# Master evidence\n\n"
    "- E-001 [public] Cut build time from 40 min to 12 min\n"
    "- E-002 [public] Built a risk dashboard used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)
TODAY = datetime.date(2026, 12, 7)


def research_text(date_line: str = "Last refreshed: 2026-12-01", vendor: str = "greenhouse") -> str:
    return (
        f"# Market research\n\n{date_line}\n\n"
        "## Role benchmarks\n\nData Engineer, senior.\n\n"
        "## Skill demand\n\nSpark, Airflow.\n\n"
        "## Compensation benchmarks\n\n- Data Engineer SGD 140000-170000 https://salaries.example/de\n\n"
        "## Company dossiers\n\nAcme: fintech.\n\n"
        f"## Target companies\n\n| company | vendor | token |\n|---|---|---|\n| Acme | {vendor} | acme |\n"
    )


def _env(tmp_path: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07", CAREER_WORKSPACE=str(tmp_path / "ws"))
    return env


def run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=60,
    )


def state_text(roadmap: bool = True) -> str:
    parts = ["# State and roadmap", "", "## Baseline", ""]
    for name, body in BASELINE.items():
        parts += [f"### {name}", body, ""]
    parts += ["## Roadmap", ""]
    if roadmap:
        for name, body in ROADMAP.items():
            parts += [f"### {name}", body, ""]
    else:
        parts += ["<!-- fill in later -->", ""]
    return "\n".join(parts)


def csv_row(ident: str, status: str) -> str:
    return (
        f"{ident},Acme,Data Engineer,manual,https://acme.example/jobs/{ident},4,Python fits,"
        f"3,Similar scope,2,Below target,4,Learns Spark,{status},2026-12-07"
    )


def write_csv(ws: Path, *rows: str) -> None:
    (ws / "03_opportunities.csv").write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")


def w0(tmp_path: Path) -> Path:
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    return tmp_path / "ws"


def w1(tmp_path: Path, status: str = "SCORED", **research: str) -> Path:
    ws = w0(tmp_path)
    (ws / "01_state_and_roadmap.md").write_text(state_text(), encoding="utf-8")
    (ws / "04_master_evidence.md").write_text(EVIDENCE, encoding="utf-8")
    (ws / "02_market_research.md").write_text(research_text(**research), encoding="utf-8")
    write_csv(ws, csv_row("j1", status))
    return ws


def feedback_lines(n: int, start: datetime.date = datetime.date(2026, 11, 1), event: str = "applied") -> list[str]:
    return [f"| {(start + datetime.timedelta(days=i)).isoformat()} | j{i} | {event} | |" for i in range(n)]


def write_feedback(ws: Path, lines: list[str], tail: str = "") -> None:
    text = "# Feedback log\n\n| date | id | event | detail |\n|---|---|---|---|\n" + "".join(f"{x}\n" for x in lines)
    (ws / "06_feedback_log.md").write_text(text + tail, encoding="utf-8")


def gate_log(ws: Path, *events: str) -> None:
    (ws / ".gate_log").write_text("".join(f"j1,{e},2026-12-07T00:00:00Z,human\n" for e in events), encoding="utf-8")


def assert_next(tmp_path: Path, expected: str, *extra: str) -> None:
    result = run(tmp_path, "next", *extra)
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected + "\n"


def snapshot(ws: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(p.relative_to(ws)): (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(ws.rglob("*")) if p.is_file()
    }


def test_tc13_w0_onboarding(tmp_path: Path) -> None:
    """TC-13 fresh workspace routes to onboarding."""
    w0(tmp_path)
    assert_next(tmp_path, "onboarding")


def test_tc14_empty_roadmap(tmp_path: Path) -> None:
    """TC-14 baseline and evidence filled, roadmap empty routes to roadmap."""
    ws = w1(tmp_path)
    (ws / "01_state_and_roadmap.md").write_text(state_text(roadmap=False), encoding="utf-8")
    assert_next(tmp_path, "roadmap")


def test_tc15_research_30_days_ok(tmp_path: Path) -> None:
    """TC-15 research refreshed exactly 30 days ago is still fresh."""
    w1(tmp_path, date_line="Last refreshed: 2026-11-07")
    assert_next(tmp_path, "WAIT gate-1 career gate status")


def test_tc16_research_31_days_stale(tmp_path: Path) -> None:
    """TC-16 research refreshed 31 days ago routes to market-research."""
    w1(tmp_path, date_line="Last refreshed: 2026-11-06")
    assert_next(tmp_path, "market-research")


def test_tc17_research_flag(tmp_path: Path) -> None:
    """TC-17 next --research forces market-research."""
    w1(tmp_path)
    assert_next(tmp_path, "market-research", "--research")


def test_tc18_unimported_inbox(tmp_path: Path) -> None:
    """TC-18 an unimported inbox file beats a NEW row."""
    ws = w1(tmp_path, status="NEW")
    (ws / "inbox" / "jds").mkdir(parents=True, exist_ok=True)
    (ws / "inbox" / "jds" / "a.md").write_text("Data Engineer at Beta\n", encoding="utf-8")
    assert_next(tmp_path, "import career import")


def test_tc19_new_row(tmp_path: Path) -> None:
    """TC-19 a NEW row routes to scoring."""
    w1(tmp_path, status="NEW")
    assert_next(tmp_path, "score 03_opportunities.csv")


def test_tc20_approved_no_draft(tmp_path: Path) -> None:
    """TC-20 approved without a resume draft routes to draft."""
    ws = w1(tmp_path, status="APPROVED")
    gate_log(ws, "approve")
    assert_next(tmp_path, "draft outputs/j1/")


def test_tc21_verified_no_notes(tmp_path: Path) -> None:
    """TC-21 verified without application notes routes to prepare-application."""
    ws = w1(tmp_path, status="VERIFIED")
    gate_log(ws, "approve", "verify")
    assert_next(tmp_path, "prepare-application outputs/j1/")


def test_tc22_interview_no_dossier(tmp_path: Path) -> None:
    """TC-22 interview without a dossier routes to interview-prep."""
    w1(tmp_path, status="INTERVIEW")
    assert_next(tmp_path, "interview-prep 05_interview_prep.md")


def test_tc23_offer_no_section(tmp_path: Path) -> None:
    """TC-23 offer without an offer section routes to offer-prep."""
    w1(tmp_path, status="OFFER")
    assert_next(tmp_path, "offer-prep 05_interview_prep.md")


def test_tc24_feedback_review_due(tmp_path: Path) -> None:
    """TC-24 fifteen applied rows route to feedback-review."""
    ws = w1(tmp_path)
    write_feedback(ws, feedback_lines(15))
    assert_next(tmp_path, "feedback-review 06_feedback_log.md")


def test_tc25_scored_waits_gate1(tmp_path: Path) -> None:
    """TC-25 a scored row waits at gate 1."""
    w1(tmp_path)
    assert_next(tmp_path, "WAIT gate-1 career gate status")


def test_tc26_approved_with_draft(tmp_path: Path) -> None:
    """TC-26 approved with a draft waits at gate 2."""
    ws = w1(tmp_path, status="APPROVED")
    (ws / "outputs" / "j1").mkdir(parents=True, exist_ok=True)
    (ws / "outputs" / "j1" / "resume.md").write_text("# Resume\n", encoding="utf-8")
    assert_next(tmp_path, "WAIT gate-2 career check draft j1")


def test_tc27_verified_with_notes(tmp_path: Path) -> None:
    """TC-27 verified with notes waits at gate 3."""
    ws = w1(tmp_path, status="VERIFIED")
    (ws / "outputs" / "j1").mkdir(parents=True, exist_ok=True)
    (ws / "outputs" / "j1" / "application_notes.md").write_text("# Notes\n", encoding="utf-8")
    assert_next(tmp_path, "WAIT gate-3 career applied j1")


def test_tc28_applied_idle(tmp_path: Path) -> None:
    """TC-28 an applied row leaves the agent idle."""
    w1(tmp_path, status="APPLIED")
    assert_next(tmp_path, "idle")


def test_tc29_work_before_wait(tmp_path: Path) -> None:
    """TC-29 a NEW row beats a SCORED row waiting at the gate."""
    ws = w1(tmp_path)
    write_csv(ws, csv_row("j1", "SCORED"), csv_row("j2", "NEW"))
    assert_next(tmp_path, "score 03_opportunities.csv")


def test_tc30_next_writes_nothing(tmp_path: Path) -> None:
    """TC-30 next leaves every workspace file byte- and mtime-identical."""
    ws = w1(tmp_path)
    before = snapshot(ws)
    assert_next(tmp_path, "WAIT gate-1 career gate status")
    assert snapshot(ws) == before


def test_tc51_check_research_and_targets(tmp_path: Path) -> None:
    """TC-51 a valid research file passes and targets lists the table."""
    w1(tmp_path)
    check = run(tmp_path, "check", "research")
    assert check.returncode == 0, check.stdout + check.stderr
    targets = run(tmp_path, "targets")
    assert targets.returncode == 0, targets.stdout + targets.stderr
    assert targets.stdout == "Acme greenhouse acme\n"


def test_tc59_unknown_vendor(tmp_path: Path) -> None:
    """TC-59 targets exits 1 on an unknown vendor."""
    w1(tmp_path, vendor="workday")
    result = run(tmp_path, "targets")
    assert result.returncode == 1
    assert "02_market_research.md:" in result.stdout
    assert "unknown vendor workday" in result.stdout


def test_tc60_mtime_ignored(tmp_path: Path) -> None:
    """TC-60 an old file mtime does not make research stale."""
    ws = w1(tmp_path)
    old = datetime.datetime.combine(TODAY - datetime.timedelta(days=60), datetime.time(12)).timestamp()
    os.utime(ws / "02_market_research.md", (old, old))
    result = run(tmp_path, "check", "research")
    assert result.returncode == 0, result.stdout + result.stderr


def test_tc132_fourteen_applied(tmp_path: Path) -> None:
    """TC-132 fourteen applied rows do not trigger a review."""
    ws = w1(tmp_path)
    write_feedback(ws, feedback_lines(14))
    assert_next(tmp_path, "WAIT gate-1 career gate status")


def test_tc133_fifteen_applied(tmp_path: Path) -> None:
    """TC-133 fifteen applied rows trigger a review."""
    ws = w1(tmp_path)
    write_feedback(ws, feedback_lines(15))
    assert_next(tmp_path, "feedback-review 06_feedback_log.md")


def test_tc134_only_rows_after_review_count(tmp_path: Path) -> None:
    """TC-134 rows before the latest review do not count."""
    ws = w1(tmp_path)
    lines = feedback_lines(15) + feedback_lines(5, start=datetime.date(2026, 12, 1))
    write_feedback(ws, lines, tail="\n## Review 2026-11-30\n\nDone.\n")
    assert_next(tmp_path, "WAIT gate-1 career gate status")


def test_tc135_loop_finished_after_review(tmp_path: Path) -> None:
    """TC-135 a loop-finished row after the review triggers a review."""
    ws = w1(tmp_path)
    write_feedback(
        ws, feedback_lines(1, start=datetime.date(2026, 12, 2), event="loop-finished"), tail="\n## Review 2026-11-30\n"
    )
    assert_next(tmp_path, "feedback-review 06_feedback_log.md")


def test_tc159_evidence_prose_only(tmp_path: Path) -> None:
    """TC-159 evidence with prose only routes to onboarding."""
    ws = w1(tmp_path)
    (ws / "04_master_evidence.md").write_text("# Master evidence\n\nI did many things.\n", encoding="utf-8")
    assert_next(tmp_path, "onboarding")


def test_tc160_missing_date_line(tmp_path: Path) -> None:
    """TC-160 research without a Last refreshed line routes to market-research."""
    w1(tmp_path, date_line="")
    assert_next(tmp_path, "market-research")


def test_tc170_w0_checks_fail(tmp_path: Path) -> None:
    """TC-170 state and research checks fail on a fresh workspace."""
    w0(tmp_path)
    assert run(tmp_path, "check", "state").returncode == 1
    assert run(tmp_path, "check", "research").returncode == 1
