"""UAT for T02: `career check ...` run as a real subprocess on temp workspaces."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

HEADER = (
    "id,company,title,source,url,skill_match,skill_reason,scope_alignment,scope_reason,"
    "compensation,compensation_reason,growth,growth_reason,status,updated"
)
BASELINE = {
    "Skills": "Python, SQL",
    "Values": "Learning",
    "Work style": "Remote-first",
    "Constraints": "Berlin only",
    "Current compensation": "EUR 120000-150000",
    "Target compensation": "EUR 150000-180000",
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
    "- E-002 [confidential: Acme Bank | Project X | 12.3] Built risk dashboard for Acme Bank used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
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


def state_text(baseline: dict[str, str] = BASELINE, roadmap: dict[str, str] = ROADMAP) -> str:
    parts = ["# State and roadmap", "", "## Baseline", ""]
    for name, body in baseline.items():
        parts += [f"### {name}", body, ""]
    parts += ["## Roadmap", ""]
    for name, body in roadmap.items():
        parts += [f"### {name}", body, ""]
    return "\n".join(parts)


def csv_row(status: str = "SCORED", skill_match: str = "4", skill_reason: str = "Python fits") -> str:
    return (
        f"j1,Acme,Data Engineer,manual,https://acme.example/jobs/1,{skill_match},{skill_reason},"
        f"3,Similar scope,2,Below target,4,Learns Spark,{status},2026-12-07"
    )


def w0(tmp_path: Path) -> Path:
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    return tmp_path / "ws"


def w1(tmp_path: Path) -> Path:
    ws = w0(tmp_path)
    (ws / "01_state_and_roadmap.md").write_text(state_text(), encoding="utf-8")
    (ws / "04_master_evidence.md").write_text(EVIDENCE, encoding="utf-8")
    (ws / "02_market_research.md").write_text(
        "# Market research\n\nLast refreshed: 2026-12-01\n\n## Companies\n\n- Acme greenhouse acme\n\n"
        "## Benchmarks\n\n- Data Engineer EUR 140000-170000 https://salaries.example/de\n",
        encoding="utf-8",
    )
    write_csv(ws, csv_row())
    return ws


def write_csv(ws: Path, *rows: str) -> None:
    (ws / "03_opportunities.csv").write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")


def append(path: Path, text: str) -> int:
    """Append one line and return its 1-based line number."""
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old and not old.endswith("\n"):
        old += "\n"
    path.write_text(old + text + "\n", encoding="utf-8")
    return old.count("\n") + 1


def check(tmp_path: Path, name: str) -> subprocess.CompletedProcess:
    return run(tmp_path, "check", name)


DOSSIER = """
## Dossier j1

### Likely loop
Recruiter, tech, manager

### Company challenges
Scaling data platform

### Questions
How is on-call run?

### Drill: Behavioral
Tell me about a conflict.
Score: 4/5

### Drill: Technical
Design a pipeline.
Score: 4/5

### Story: Faster builds
Cut build time [E-001].

### Rubric
Clarity, impact, depth
"""

OFFER = """
## Offer j1

### Versus baseline
Above current

### Versus benchmarks
At median

### Talking points
Scope growth

### Counter-offer
EUR 170000-185000 because of market data

### Likely pushback
Budget band
"""


@pytest.mark.parametrize("_", [None], ids=["TC-05 w0 checks pass"])
def test_tc_05_w0_checks_pass(tmp_path: Path, _) -> None:
    """TC-05 w0 checks pass"""
    w0(tmp_path)
    for name in ("evidence", "pii", "opportunities", "prep", "offer", "feedback"):
        result = check(tmp_path, name)
        assert result.returncode == 0, (name, result.stdout, result.stderr)
    assert check(tmp_path, "evidence").stdout.strip() == "0 evidence bullets"
    assert check(tmp_path, "pii").stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-31 evidence ok"])
def test_tc_31_evidence_ok(tmp_path: Path, _) -> None:
    """TC-31 evidence ok"""
    w1(tmp_path)
    result = check(tmp_path, "evidence")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "3 evidence bullets"


@pytest.mark.parametrize("_", [None], ids=["TC-32 evidence bullet without tag"])
def test_tc_32_evidence_bullet_without_tag(tmp_path: Path, _) -> None:
    """TC-32 evidence bullet without tag"""
    ws = w1(tmp_path)
    n = append(ws / "04_master_evidence.md", "- E-014 Led a team")
    result = check(tmp_path, "evidence")
    assert result.returncode == 1
    assert re.match(r"^04_master_evidence\.md:\d+: ", result.stdout)
    assert result.stdout.splitlines() == [f"04_master_evidence.md:{n}: bad evidence bullet"]


@pytest.mark.parametrize("_", [None], ids=["TC-33 evidence bullet bad tag"])
def test_tc_33_evidence_bullet_bad_tag(tmp_path: Path, _) -> None:
    """TC-33 evidence bullet bad tag"""
    ws = w1(tmp_path)
    n = append(ws / "04_master_evidence.md", "- E-020 [secret] x")
    result = check(tmp_path, "evidence")
    assert result.returncode == 1
    assert f"04_master_evidence.md:{n}: bad evidence bullet" in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-34 duplicate evidence id"])
def test_tc_34_duplicate_evidence_id(tmp_path: Path, _) -> None:
    """TC-34 duplicate evidence id"""
    ws = w1(tmp_path)
    n = append(ws / "04_master_evidence.md", "- E-001 [public] Again")
    result = check(tmp_path, "evidence")
    assert result.returncode == 1
    assert f"04_master_evidence.md:{n}: duplicate E-001 (first at line 3)" in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-37 pii ok on w1"])
def test_tc_37_pii_ok_on_w1(tmp_path: Path, _) -> None:
    """TC-37 pii ok on w1"""
    w1(tmp_path)
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-38 phone reported without value"])
def test_tc_38_phone_reported_without_value(tmp_path: Path, _) -> None:
    """TC-38 phone reported without value"""
    ws = w1(tmp_path)
    n = append(ws / "06_feedback_log.md", "Call me on +44 20 7946 0958")
    result = check(tmp_path, "pii")
    assert result.returncode == 1
    assert f"06_feedback_log.md:{n}: pii phone" in result.stdout
    assert "7946" not in result.stdout + result.stderr


@pytest.mark.parametrize("_", [None], ids=["TC-39 email reported without value"])
def test_tc_39_email_reported_without_value(tmp_path: Path, _) -> None:
    """TC-39 email reported without value"""
    ws = w1(tmp_path)
    n = append(ws / "05_interview_prep.md", "Mail jane@example.com")
    result = check(tmp_path, "pii")
    assert result.returncode == 1
    assert f"05_interview_prep.md:{n}: pii email" in result.stdout
    assert "jane" not in result.stdout + result.stderr


@pytest.mark.parametrize("_", [None], ids=["TC-42 placeholder header allowed"])
def test_tc_42_placeholder_header_allowed(tmp_path: Path, _) -> None:
    """TC-42 placeholder header allowed"""
    ws = w1(tmp_path)
    (ws / "outputs" / "j1").mkdir(parents=True)
    (ws / "outputs" / "j1" / "resume.md").write_text("[NAME] | [EMAIL] | [PHONE]\n\n# Resume\n", encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-43 current compensation must be range"])
def test_tc_43_current_compensation_must_be_range(tmp_path: Path, _) -> None:
    """TC-43 current compensation must be range"""
    ws = w1(tmp_path)
    state = ws / "01_state_and_roadmap.md"
    state.write_text(state_text({**BASELINE, "Current compensation": "EUR 130000"}), encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 1
    assert "### Current compensation must be a range" in result.stdout
    assert result.stdout.startswith("01_state_and_roadmap.md:")
    state.write_text(state_text(), encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-44 employer names and figures allowed"])
def test_tc_44_employer_names_and_figures_allowed(tmp_path: Path, _) -> None:
    """TC-44 employer names and figures allowed"""
    ws = w1(tmp_path)
    append(ws / "04_master_evidence.md", "Acme Bank revenue 12.3 million, 120 analysts")
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-46 state ok"])
def test_tc_46_state_ok(tmp_path: Path, _) -> None:
    """TC-46 state ok"""
    w1(tmp_path)
    result = check(tmp_path, "state")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-47 missing portfolio"])
def test_tc_47_missing_portfolio(tmp_path: Path, _) -> None:
    """TC-47 missing portfolio"""
    ws = w1(tmp_path)
    roadmap = {k: v for k, v in ROADMAP.items() if k != "Portfolio"}
    (ws / "01_state_and_roadmap.md").write_text(state_text(roadmap=roadmap), encoding="utf-8")
    result = check(tmp_path, "state")
    assert result.returncode == 1
    assert "missing ### Portfolio" in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-82 opportunities ok"])
def test_tc_82_opportunities_ok(tmp_path: Path, _) -> None:
    """TC-82 opportunities ok"""
    w1(tmp_path)
    result = check(tmp_path, "opportunities")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "1 rows ok"


@pytest.mark.parametrize("_", [None], ids=["TC-83 empty score"])
def test_tc_83_empty_score(tmp_path: Path, _) -> None:
    """TC-83 empty score"""
    ws = w1(tmp_path)
    write_csv(ws, csv_row(skill_match=""))
    result = check(tmp_path, "opportunities")
    assert result.returncode == 1
    assert re.match(r"^03_opportunities\.csv:2: ", result.stdout)
    assert "03_opportunities.csv:2: skill_match empty" in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-88 gate events required"])
def test_tc_88_gate_events_required(tmp_path: Path, _) -> None:
    """TC-88 gate events required"""
    ws = w1(tmp_path)
    assert not (ws / ".gate_log").exists()
    for status, event in (("APPROVED", "approve"), ("VERIFIED", "verify"), ("APPLIED", "applied")):
        write_csv(ws, csv_row(status=status))
        result = check(tmp_path, "opportunities")
        assert result.returncode == 1, status
        assert f"03_opportunities.csv:2: missing gate event {event} for j1" in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-126 full dossier ok"])
def test_tc_126_full_dossier_ok(tmp_path: Path, _) -> None:
    """TC-126 full dossier ok"""
    ws = w1(tmp_path)
    write_csv(ws, csv_row(status="INTERVIEW"))
    append(ws / "05_interview_prep.md", DOSSIER)
    result = check(tmp_path, "prep")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-136 feedback gap ok"])
def test_tc_136_feedback_gap_ok(tmp_path: Path, _) -> None:
    """TC-136 feedback gap ok"""
    ws = w1(tmp_path)
    append(ws / "06_feedback_log.md", "## Review 2026-12-07\n\n- gap: low callbacks -> 01_state_and_roadmap.md")
    result = check(tmp_path, "feedback")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-138 full offer ok"])
def test_tc_138_full_offer_ok(tmp_path: Path, _) -> None:
    """TC-138 full offer ok"""
    ws = w1(tmp_path)
    write_csv(ws, csv_row(status="OFFER"))
    append(ws / "05_interview_prep.md", OFFER)
    result = check(tmp_path, "offer")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-141 no offer row ok"])
def test_tc_141_no_offer_row_ok(tmp_path: Path, _) -> None:
    """TC-141 no offer row ok"""
    w1(tmp_path)
    result = check(tmp_path, "offer")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("_", [None], ids=["TC-161 recruiter contact in posting warns, csv pii fails"])
def test_tc_161_pii_in_inbox_and_csv(tmp_path: Path, _) -> None:
    """TC-161 recruiter contact in a posting only warns; csv pii still fails."""
    ws = w1(tmp_path)
    (ws / "inbox" / "jds" / "a.txt").write_text("Recruiter +44 20 7946 0958\n", encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout
    assert "warning inbox/jds/a.txt:1: pii phone" in result.stdout
    assert "7946" not in result.stdout
    (ws / "inbox" / "jds" / "a.txt").unlink()
    write_csv(ws, csv_row(skill_reason="contact jane@example.com"))
    result = check(tmp_path, "pii")
    assert result.returncode == 1
    assert "03_opportunities.csv:2: pii email" in result.stdout
    assert "jane" not in result.stdout


@pytest.mark.parametrize("_", [None], ids=["TC-162 evidence check includes pii"])
def test_tc_162_evidence_check_includes_pii(tmp_path: Path, _) -> None:
    """TC-162 evidence check includes pii"""
    ws = w1(tmp_path)
    n = append(ws / "04_master_evidence.md", "Reach me at jane@example.com")
    result = check(tmp_path, "evidence")
    assert result.returncode == 1
    assert f"04_master_evidence.md:{n}: pii email" in result.stdout
    assert "jane" not in result.stdout + result.stderr
