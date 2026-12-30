"""Unit tests for :mod:`career.checks` (guide §5, tests 10-39)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import NotInitialised, UsageError, checks, commands, csvdb, gatelog
from career import ws as ws_mod
from career.__main__ import main
from career.checks import BASELINE_HEADINGS, OFFER_HEADINGS, ROADMAP_HEADINGS, SCORE_PAIRS, TRAJECTORIES
from career.commands import cmd_check

BASELINE = {
    "Skills": "Python, SQL",
    "Values": "Learning",
    "Work style": "Structured",
    "Constraints": "Berlin",
    "Current compensation": "EUR 120000-150000",
    "Target compensation": "EUR 150000-180000",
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
    "- E-002 [confidential: Acme Bank | Project X | 12.3] Built risk dashboard for Acme Bank used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)
MARKET = (
    "# Market research\n"
    "\n"
    "Last refreshed: 2026-12-01\n"
    "\n"
    "## Role benchmarks\n"
    "- Data Engineer: EUR 120000-150000 https://example.com/bench\n"
    "\n"
    "## Target companies\n"
    "Acme greenhouse acme\n"
)
ROW = {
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


@pytest.fixture(autouse=True)
def _fixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")
    monkeypatch.delenv("CAREER_AGENT", raising=False)


def state_text(omit: str | None = None, empty: str | None = None, omit_section: str | None = None) -> str:
    lines = ["# State and roadmap", ""]
    for section, entries in (("Baseline", BASELINE), ("Roadmap", ROADMAP)):
        if section == omit_section:
            continue
        lines.extend([f"## {section}", ""])
        for name, body in entries.items():
            if name == omit:
                continue
            lines.extend([f"### {name}", "", "<!-- empty -->" if name == empty else body, ""])
    return "\n".join(lines)


def prep_with_dossier(omit: str | None = None) -> str:
    entries = [
        ("Likely loop", "System design and coding."),
        ("Company challenges", "Scaling."),
        ("Questions", "What is the roadmap?"),
        ("Drill: Behavioral", "Score: 4/5"),
        ("Drill: Technical", "Score: 4/5"),
        ("Rubric", "Communication 5."),
        ("Story: Build speed", "Cut build time [E-001]."),
    ]
    parts = ["# Interview prep", "", "## Dossier j1", ""]
    for name, body in entries:
        if name == omit:
            continue
        parts.extend([f"### {name}", "", body, ""])
    return "\n".join(parts)


def offer_text(omit: str | None = None, counter: str = "EUR 170000-185000") -> str:
    entries = [
        ("Versus baseline", "Better pay."),
        ("Versus benchmarks", "Above median."),
        ("Talking points", "Scope."),
        ("Counter-offer", counter),
        ("Likely pushback", "Budget."),
    ]
    parts = ["# Interview prep", "", "## Offer j1", ""]
    for name, body in entries:
        if name == omit:
            continue
        parts.extend([f"### {name}", "", body, ""])
    return "\n".join(parts)


def w1(base: Path) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / "01_state_and_roadmap.md", state_text())
    ws_mod.atomic_write(ws / "02_market_research.md", MARKET)
    ws_mod.atomic_write(ws / "04_master_evidence.md", EVIDENCE)
    csvdb.write_rows(ws, [dict(ROW)])
    return ws


def write(ws: Path, name: str, text: str) -> None:
    ws_mod.atomic_write(ws / name, text)


def append(ws: Path, name: str, extra: str) -> None:
    write(ws, name, (ws / name).read_text(encoding="utf-8") + extra)


def set_row(ws: Path, **changes: str) -> None:
    rows = csvdb.read_rows(ws)
    rows[0].update(changes)
    csvdb.write_rows(ws, rows)


def line_of(text: str, needle: str) -> int:
    return text.split("\n").index(needle) + 1


def check(ws: Path, name: str, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    code = cmd_check(ws, name)
    return code, capsys.readouterr().out


def test_tc_35_evidence_id_needs_three_digits(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-35 evidence ID needs three or more digits."""
    ws = w1(tmp_path)
    text = EVIDENCE + "- E-1 [public] x\n"
    write(ws, "04_master_evidence.md", text)
    code, out = check(ws, "evidence", capsys)
    assert code == 1
    assert f"04_master_evidence.md:{line_of(text, '- E-1 [public] x')}: bad evidence bullet" in out.splitlines()


def test_tc_36_confidential_terms(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-36 confidential terms are parsed, prose and headings are allowed."""
    ws = w1(tmp_path)
    text = "# Master evidence\n\nProse line.\n\n- E-005 [confidential: A | B] x\n\n## Heading\n"
    write(ws, "04_master_evidence.md", text)
    code, out = check(ws, "evidence", capsys)
    assert code == 0
    assert out.splitlines() == ["1 evidence bullets"]
    parsed = checks.parse_evidence(text)
    assert parsed["E-005"].tag == "confidential"
    assert parsed["E-005"].terms == ("A", "B")

    bare = "# Master evidence\n\n- E-005 [confidential] x\n"
    write(ws, "04_master_evidence.md", bare)
    code, out = check(ws, "evidence", capsys)
    assert code == 0
    assert checks.parse_evidence(bare)["E-005"].terms == ()


def test_evidence_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name, extra in (("no_tag", "- E-014 Led a team"), ("secret", "- E-020 [secret] x")):
        ws = w1(tmp_path / name)
        text = EVIDENCE + extra + "\n"
        write(ws, "04_master_evidence.md", text)
        code, out = check(ws, "evidence", capsys)
        assert code == 1
        assert f"04_master_evidence.md:{line_of(text, extra)}: bad evidence bullet" in out.splitlines()

    ws = w1(tmp_path / "duplicate")
    text = EVIDENCE + "- E-001 [public] duplicate\n"
    write(ws, "04_master_evidence.md", text)
    code, out = check(ws, "evidence", capsys)
    assert code == 1
    assert f"04_master_evidence.md:{line_of(text, '- E-001 [public] duplicate')}: duplicate E-001 (first at line 3)" in (
        out.splitlines()
    )

    ws = w1(tmp_path / "comment")
    write(ws, "04_master_evidence.md", EVIDENCE + "<!--\n- E-011 [secret] x\n-->\n")
    assert check(ws, "evidence", capsys)[0] == 0


def test_tc_45_email_in_comment_ignored(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-45 an e-mail inside an HTML comment is ignored."""
    ws = w1(tmp_path)
    write(ws, "05_interview_prep.md", "# Interview prep\n\n<!-- jane@example.com -->\n")
    assert check(ws, "pii", capsys)[0] == 0


def test_pii_scope(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path / "txt")
    (ws / "outputs" / "j1").mkdir()
    (ws / "outputs" / "j1" / "notes.txt").write_text("jane@example.com\n", encoding="utf-8", newline="")
    code, out = check(ws, "pii", capsys)
    assert code == 1
    assert out.splitlines()[0].startswith("outputs/j1/notes.txt:1: pii email")
    assert "jane" not in out

    other = w1(tmp_path / "json")
    (other / "x.json").write_text('{"email": "jane@example.com"}\n', encoding="utf-8", newline="")
    assert checks.check_pii(other) == []
    assert check(other, "pii", capsys)[0] == 0


def test_pii_scans_csv_as_text_and_any_suffix_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-161 PII in the CSV is scanned; a scanned suffix is matched case-insensitively."""
    ws = w1(tmp_path / "csv")
    set_row(ws, skill_reason="Ask jane@example.com")
    code, out = check(ws, "pii", capsys)
    assert code == 1
    assert "03_opportunities.csv:2: pii email" in out.splitlines()
    assert "jane" not in out

    ws = w1(tmp_path / "suffix")
    (ws / "outputs" / "UPPER.MD").write_text("+44 20 7946 0958\n", encoding="utf-8", newline="")
    code, out = check(ws, "pii", capsys)
    assert code == 1
    assert "outputs/UPPER.MD:1: pii phone" in out.splitlines()
    assert "7946" not in out


def test_pii_compensation_in_state_file(tmp_path: Path) -> None:
    ws = w1(tmp_path)
    write(ws, "01_state_and_roadmap.md", state_text().replace("EUR 120000-150000", "EUR 130000"))
    errors = [error for error in checks.check_pii(ws) if "### Current compensation must be a range" in error]
    assert len(errors) == 1


def test_pii_in_job_posting_warns_not_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A posting with recruiter contact details only warns; no check fails on it."""
    ws = w1(tmp_path)
    (ws / "inbox" / "jds" / "a.txt").write_text("Recruiter +44 20 7946 0958\n", encoding="utf-8", newline="")
    code, out = check(ws, "pii", capsys)
    assert code == 0
    assert "warning inbox/jds/a.txt:1: pii phone" in out.splitlines()
    assert "7946" not in out
    assert out.splitlines()[-1] == "ok"
    for name in ("evidence", "state", "opportunities", "prep", "offer", "feedback"):
        assert not any("inbox/jds" in error for error in commands.CHECKS[name](ws))
    assert checks.check_pii_warnings(ws) == ["warning inbox/jds/a.txt:1: pii phone"]


def test_pii_in_job_posting_subfolder_warns(tmp_path: Path) -> None:
    """Postings in nested folders under inbox/jds also only warn."""
    ws = w1(tmp_path)
    (ws / "inbox" / "jds" / "sub").mkdir()
    (ws / "inbox" / "jds" / "sub" / "b.md").write_text("jane@example.com\n", encoding="utf-8", newline="")
    assert checks.check_pii(ws) == []
    assert checks.check_pii_warnings(ws) == ["warning inbox/jds/sub/b.md:1: pii email"]


def test_pii_outside_job_posting_still_fails(tmp_path: Path) -> None:
    """Non-posting files keep the hard PII error, and the CSV is not a posting."""
    ws = w1(tmp_path)
    set_row(ws, skill_reason="Ask jane@example.com")
    assert any("03_opportunities.csv:2: pii email" in error for error in checks.check_pii(ws))
    assert checks.check_pii_warnings(ws) == []


@pytest.mark.parametrize("name", ["evidence", "state", "opportunities", "prep", "offer", "feedback"])
def test_tc_162_pii_runs_inside_every_check(tmp_path: Path, name: str) -> None:
    """TC-162 every non-PII check also runs the PII check."""
    ws = w1(tmp_path)
    write(ws, "04_master_evidence.md", EVIDENCE + "Contact jane@example.com\n")
    errors = commands.CHECKS[name](ws)
    assert any("pii email" in error for error in errors)


@pytest.mark.parametrize("heading", [*BASELINE_HEADINGS, *ROADMAP_HEADINGS[:4]])
@pytest.mark.parametrize("mode", ["missing", "empty"])
def test_tc_48_missing_or_empty_heading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], heading: str, mode: str
) -> None:
    """TC-48 each required state heading missing or empty fails."""
    ws = w1(tmp_path)
    text = state_text(omit=heading) if mode == "missing" else state_text(empty=heading)
    write(ws, "01_state_and_roadmap.md", text)
    code, out = check(ws, "state", capsys)
    assert code == 1
    assert f"### {heading}" in out


def test_state_portfolio_and_missing_section(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path / "portfolio")
    write(ws, "01_state_and_roadmap.md", state_text(omit="Portfolio"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    assert "### Portfolio" in out

    ws = w1(tmp_path / "roadmap")
    write(ws, "01_state_and_roadmap.md", state_text(omit_section="Roadmap"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    for name in ROADMAP_HEADINGS:
        assert f"### {name}" in out

    ws = w1(tmp_path / "baseline")
    write(ws, "01_state_and_roadmap.md", state_text(omit_section="Baseline"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    for name in BASELINE_HEADINGS:
        assert f"01_state_and_roadmap.md:1: missing ### {name}" in out.splitlines()


def test_tc_49_trajectory_values(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-49 Trajectory must be one of the three values."""
    ws = w1(tmp_path / "bad")
    write(ws, "01_state_and_roadmap.md", state_text().replace("Linear Progression", "Big Jump"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    assert "### Trajectory" in out
    for value in TRAJECTORIES:
        ws = w1(tmp_path / value.replace(" ", "_"))
        write(ws, "01_state_and_roadmap.md", state_text().replace("Linear Progression", value))
        assert check(ws, "state", capsys)[0] == 0


def test_tc_50_target_compensation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-50 Target compensation must be a range."""
    ws = w1(tmp_path / "bad")
    write(ws, "01_state_and_roadmap.md", state_text().replace("EUR 150000-180000", "lots"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    assert "### Target compensation must be a range" in out

    ws = w1(tmp_path / "good")
    write(ws, "01_state_and_roadmap.md", state_text().replace("EUR 150000-180000", "EUR 150000-180000"))
    assert check(ws, "state", capsys)[0] == 0


def test_tc_163_state_dedupes_compensation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-163 the current-compensation error appears exactly once."""
    ws = w1(tmp_path)
    write(ws, "01_state_and_roadmap.md", state_text().replace("EUR 120000-150000", "EUR 130000"))
    code, out = check(ws, "state", capsys)
    assert code == 1
    lines = [line for line in out.splitlines() if "### Current compensation" in line]
    assert len(lines) == 1


def test_opportunities_ok(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path)
    code, out = check(ws, "opportunities", capsys)
    assert code == 0
    assert out.splitlines() == ["1 rows ok"]


@pytest.mark.parametrize("reason_key", [reason for _, reason in SCORE_PAIRS])
def test_tc_84_empty_reason(tmp_path: Path, capsys: pytest.CaptureFixture[str], reason_key: str) -> None:
    """TC-84 an empty reason fails on the row line."""
    ws = w1(tmp_path)
    set_row(ws, **{reason_key: ""})
    code, out = check(ws, "opportunities", capsys)
    assert code == 1
    assert f"03_opportunities.csv:2: {reason_key} empty" in out.splitlines()


@pytest.mark.parametrize("score_key", [score for score, _ in SCORE_PAIRS])
@pytest.mark.parametrize("value", ["6", "0", "high", " 4", "4.0"])
def test_tc_85_bad_score(tmp_path: Path, capsys: pytest.CaptureFixture[str], score_key: str, value: str) -> None:
    """TC-85 a score outside 1-5 or n/a fails."""
    ws = w1(tmp_path)
    set_row(ws, **{score_key: value})
    code, out = check(ws, "opportunities", capsys)
    assert code == 1
    assert f"{score_key} must be 1-5 or n/a" in out


@pytest.mark.parametrize(("score_key", "reason_key"), SCORE_PAIRS)
def test_tc_86_na_score_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], score_key: str, reason_key: str
) -> None:
    """TC-86 an n/a score needs a reason starting "n/a: "."""
    ws = w1(tmp_path / "ok")
    set_row(ws, **{score_key: "n/a", reason_key: "n/a: no salary shown"})
    assert check(ws, "opportunities", capsys)[0] == 0

    ws = w1(tmp_path / "bad")
    set_row(ws, **{score_key: "n/a", reason_key: "no salary"})
    code, out = check(ws, "opportunities", capsys)
    assert code == 1
    assert f'{reason_key} must start "n/a: "' in out

    ws = w1(tmp_path / "empty_suffix")
    set_row(ws, **{score_key: "n/a", reason_key: "n/a:"})
    assert check(ws, "opportunities", capsys)[0] == 1


def test_tc_87_new_row_needs_no_scores(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-87 a NEW row with empty scores passes."""
    ws = w1(tmp_path)
    set_row(
        ws,
        status="NEW",
        skill_match="",
        skill_reason="",
        scope_alignment="",
        scope_reason="",
        compensation="",
        compensation_reason="",
        growth="",
        growth_reason="",
    )
    assert check(ws, "opportunities", capsys)[0] == 0


def test_opportunities_withdrawn_and_late_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty_scores = {
        "skill_match": "",
        "skill_reason": "",
        "scope_alignment": "",
        "scope_reason": "",
        "compensation": "",
        "compensation_reason": "",
        "growth": "",
        "growth_reason": "",
    }
    ws = w1(tmp_path / "withdrawn")
    set_row(ws, status="WITHDRAWN", **empty_scores)
    assert check(ws, "opportunities", capsys)[0] == 0

    ws = w1(tmp_path / "interview")
    set_row(ws, status="INTERVIEW", **empty_scores)
    assert check(ws, "opportunities", capsys)[0] == 1

    for status, event in (("APPROVED", "approve"), ("VERIFIED", "verify"), ("APPLIED", "applied")):
        ws = w1(tmp_path / status.lower())
        set_row(ws, status=status)
        code, out = check(ws, "opportunities", capsys)
        assert code == 1
        assert f"missing gate event {event} for j1" in out
        gatelog.append(ws, "j1", event)
        assert check(ws, "opportunities", capsys)[0] == 0


def test_opportunities_whitespace_only_reason(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A reason that is only whitespace counts as empty (the guide says ``strip()``)."""
    ws = w1(tmp_path)
    set_row(ws, skill_reason="   ")
    code, out = check(ws, "opportunities", capsys)
    assert code == 1
    assert "03_opportunities.csv:2: skill_reason empty" in out.splitlines()


def test_bad_csv_header_is_not_caught(tmp_path: Path) -> None:
    """TC-04 / common point 4: a wrong header raises ``UsageError``, it is never swallowed."""
    ws = w1(tmp_path)
    write(ws, "03_opportunities.csv", "id,company\nj1,Acme\n")
    with pytest.raises(UsageError):
        cmd_check(ws, "opportunities")


def test_opportunities_line_numbers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path)
    rows = [dict(ROW), dict(ROW), dict(ROW)]
    rows[2]["skill_match"] = ""
    csvdb.write_rows(ws, rows)
    code, out = check(ws, "opportunities", capsys)
    assert code == 1
    assert out.splitlines() == ["03_opportunities.csv:4: skill_match empty"]


def test_tc_127_missing_dossier_heading(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-127 each required dossier heading is required."""
    ws = w1(tmp_path / "complete")
    set_row(ws, status="INTERVIEW")
    write(ws, "05_interview_prep.md", prep_with_dossier())
    assert check(ws, "prep", capsys)[0] == 0

    for name in ("Likely loop", "Company challenges", "Questions", "Drill: Behavioral"):
        ws = w1(tmp_path / name.replace(" ", "_").replace(":", ""))
        set_row(ws, status="INTERVIEW")
        write(ws, "05_interview_prep.md", prep_with_dossier(omit=name))
        code, out = check(ws, "prep", capsys)
        assert code == 1
        assert f"missing ### {name}" in out

    ws = w1(tmp_path / "no_dossier")
    set_row(ws, status="INTERVIEW")
    write(ws, "05_interview_prep.md", "# Interview prep\n")
    code, out = check(ws, "prep", capsys)
    assert code == 1
    assert "missing ## Dossier j1" in out


def test_tc_128_story_evidence_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-128 stories must cite known evidence IDs."""
    ws = w1(tmp_path)
    set_row(ws, status="INTERVIEW")
    text = (
        "# Interview prep\n\n## Dossier j1\n\n"
        "### Likely loop\n\nLoop.\n\n"
        "### Company challenges\n\nChallenges.\n\n"
        "### Questions\n\nQ?\n\n"
        "### Drill: Behavioral\n\nScore: 4/5\n\n"
        "### Drill: Technical\n\nScore: 4/5\n\n"
        "### Rubric\n\nRubric text.\n\n"
        "### Story: No id\n\nNo citation here.\n\n"
        "### Story: Unknown\n\nCites [E-099].\n"
    )
    write(ws, "05_interview_prep.md", text)
    code, out = check(ws, "prep", capsys)
    assert code == 1
    story_errors = [line for line in out.splitlines() if "story cites" in line]
    assert len(story_errors) == 2
    assert (
        f"05_interview_prep.md:{line_of(text, '### Story: No id')}: story cites no evidence ID"
        in story_errors
    )
    assert (
        f"05_interview_prep.md:{line_of(text, '### Story: Unknown')}: story cites unknown E-099"
        in story_errors
    )


def test_tc_129_drill_needs_score(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-129 a drill without Score: n/5 fails at its heading."""
    ws = w1(tmp_path)
    set_row(ws, status="INTERVIEW")
    text = prep_with_dossier().replace("### Drill: Behavioral\n\nScore: 4/5", "### Drill: Behavioral\n\nNo score")
    write(ws, "05_interview_prep.md", text)
    code, out = check(ws, "prep", capsys)
    assert code == 1
    line = line_of(text, "### Drill: Behavioral")
    assert f"05_interview_prep.md:{line}: ### Drill: Behavioral has no Score: n/5" in out


def test_tc_130_rubric_required(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-130 a dossier needs ### Rubric."""
    ws = w1(tmp_path)
    set_row(ws, status="INTERVIEW")
    write(ws, "05_interview_prep.md", prep_with_dossier(omit="Rubric"))
    code, out = check(ws, "prep", capsys)
    assert code == 1
    assert "missing ### Rubric" in out


def test_tc_131_case_study_instead_of_technical(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-131 Drill: Case study may replace Drill: Technical."""
    ws = w1(tmp_path / "case")
    set_row(ws, status="INTERVIEW")
    write(ws, "05_interview_prep.md", prep_with_dossier().replace("Drill: Technical", "Drill: Case study"))
    assert check(ws, "prep", capsys)[0] == 0

    ws = w1(tmp_path / "neither")
    set_row(ws, status="INTERVIEW")
    text = prep_with_dossier().replace("### Drill: Technical\n\nScore: 4/5\n\n", "")
    write(ws, "05_interview_prep.md", text)
    code, out = check(ws, "prep", capsys)
    assert code == 1
    assert "Drill: Technical or Drill: Case study" in out


def test_prep_ignores_non_interview_rows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = w1(tmp_path)
    assert check(ws, "prep", capsys)[0] == 0


def test_tc_137_feedback_gap_lines(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-137 gap lines need an arrow and a known file."""
    ws = w1(tmp_path / "no_arrow")
    append(ws, "06_feedback_log.md", "- gap: low callbacks\n")
    code, out = check(ws, "feedback", capsys)
    assert code == 1
    assert 'gap line needs "-> <file>"' in out

    ws = w1(tmp_path / "unknown")
    append(ws, "06_feedback_log.md", "- gap: x -> notes.txt\n")
    code, out = check(ws, "feedback", capsys)
    assert code == 1
    assert "gap names unknown file notes.txt" in out

    ws = w1(tmp_path / "known")
    append(ws, "06_feedback_log.md", "- gap: x -> 01_state_and_roadmap.md\n")
    assert check(ws, "feedback", capsys)[0] == 0


def test_tc_139_offer_headings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-139 each required offer heading is required."""
    ws = w1(tmp_path / "complete")
    set_row(ws, status="OFFER")
    write(ws, "05_interview_prep.md", offer_text())
    assert check(ws, "offer", capsys)[0] == 0

    for name in OFFER_HEADINGS:
        ws = w1(tmp_path / name.replace(" ", "_"))
        set_row(ws, status="OFFER")
        write(ws, "05_interview_prep.md", offer_text(omit=name))
        code, out = check(ws, "offer", capsys)
        assert code == 1
        assert f"missing ### {name}" in out

    ws = w1(tmp_path / "no_offer")
    set_row(ws, status="OFFER")
    write(ws, "05_interview_prep.md", "# Interview prep\n")
    code, out = check(ws, "offer", capsys)
    assert code == 1
    assert "missing ## Offer j1" in out


def test_tc_140_counter_offer_needs_range(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-140 the counter-offer needs a range."""
    ws = w1(tmp_path / "bad")
    set_row(ws, status="OFFER")
    write(ws, "05_interview_prep.md", offer_text(counter="more money"))
    code, out = check(ws, "offer", capsys)
    assert code == 1
    assert "### Counter-offer needs a range" in out

    ws = w1(tmp_path / "good")
    set_row(ws, status="OFFER")
    write(ws, "05_interview_prep.md", offer_text(counter="EUR 170000-185000 because scope"))
    assert check(ws, "offer", capsys)[0] == 0


def test_cmd_check_not_initialised(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(NotInitialised):
        cmd_check(empty, "pii")


def test_main_check_dispatch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    capsys.readouterr()
    assert main(["check", "pii", "--workspace", str(ws)]) == 0
    assert capsys.readouterr().out.splitlines() == ["ok"]
    with pytest.raises(SystemExit) as exc:
        main(["check", "bogus", "--workspace", str(ws)])
    assert exc.value.code == 2
