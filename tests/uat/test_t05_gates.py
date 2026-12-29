"""UAT for T05: gates, draft checks and status transitions as real `career` subprocesses."""

from __future__ import annotations

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_t03_route import csv_row, research_text, state_text, write_csv

EVIDENCE = (
    "# Master evidence\n\n"
    "- E-001 [public] Cut build time from 40 min to 12 min\n"
    "- E-002 [confidential: Acme Bank | Project X | 12.3] Built risk dashboard for Acme Bank used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)
HEADER = "[NAME] | [EMAIL] | [PHONE]"
BULLET1 = "- Cut build time from 40 min to 12 min [E-001]"
BULLET2 = "- Built a risk dashboard for a Tier-1 bank used by 120 analysts [E-002]"
FEEDBACK = "06_feedback_log.md"
GATE_LOG = ".gate_log"
CSV = "03_opportunities.csv"


def run(tmp_path: Path, *args: str, agent: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07", CAREER_WORKSPACE=str(tmp_path / "ws"))
    if agent:
        env["CAREER_AGENT"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "career", *args], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60
    )


def ok(tmp_path: Path, *args: str) -> None:
    result = run(tmp_path, *args)
    assert result.returncode == 0, (args, result.stdout, result.stderr)


def w0(tmp_path: Path) -> Path:
    ok(tmp_path, "init")
    return tmp_path / "ws"


def w1(tmp_path: Path, *rows: str) -> Path:
    ws = w0(tmp_path)
    (ws / "01_state_and_roadmap.md").write_text(state_text(), encoding="utf-8")
    (ws / "04_master_evidence.md").write_text(EVIDENCE, encoding="utf-8")
    (ws / "02_market_research.md").write_text(research_text(), encoding="utf-8")
    write_csv(ws, *(rows or (csv_row("j1", "SCORED"),)))
    return ws


def resume(header: str = HEADER, extra: str | None = None, generalised: bool = True, bullet1: str = BULLET1) -> str:
    lines = [header, "", "# Resume", "", bullet1, BULLET2, ""]
    if extra is not None:
        lines.append(extra)
    lines.append("## Changes for review")
    if generalised:
        lines.append("- [E-002] generalised")
    return "\n".join(lines) + "\n"


def plain(title: str, extra: str | None = None) -> str:
    lines = [HEADER, "", f"# {title}", ""]
    if extra is not None:
        lines.append(extra)
    lines.append("A short clean paragraph.")
    return "\n".join(lines) + "\n"


def drafts(ws: Path, ident: str = "j1", **texts: str) -> Path:
    folder = ws / "outputs" / ident
    folder.mkdir(parents=True, exist_ok=True)
    defaults = {"resume.md": resume(), "pitch.md": plain("Pitch"), "outreach.md": plain("Outreach")}
    for name, text in defaults.items():
        (folder / name).write_text(texts.get(name.split(".")[0], text), encoding="utf-8")
    return folder


def setup_d(tmp_path: Path, **texts: str) -> Path:
    ws = w1(tmp_path)
    ok(tmp_path, "approve", "j1")
    drafts(ws, **texts)
    return ws


def verified(tmp_path: Path) -> Path:
    ws = setup_d(tmp_path)
    ok(tmp_path, "verify", "j1")
    return ws


def applied(tmp_path: Path) -> Path:
    ws = verified(tmp_path)
    ok(tmp_path, "final", "j1")
    ok(tmp_path, "applied", "j1")
    return ws


def interview(tmp_path: Path) -> Path:
    ws = applied(tmp_path)
    ok(tmp_path, "status", "j1", "INTERVIEW")
    return ws


def rows(ws: Path) -> list[dict[str, str]]:
    with (ws / CSV).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def status(ws: Path) -> str:
    return rows(ws)[0]["status"]


def snapshot(ws: Path) -> dict[str, bytes]:
    return {str(p.relative_to(ws)): p.read_bytes() for p in sorted(ws.rglob("*")) if p.is_file()}


def feedback_rows(ws: Path) -> list[str]:
    return [line for line in (ws / FEEDBACK).read_text(encoding="utf-8").split("\n") if "| j1 |" in line]


def line_no(text: str, needle: str) -> int:
    return text.split("\n").index(needle) + 1


def test_tc08_bad_usage(tmp_path: Path) -> None:
    """TC-08 unknown command and missing id exit 2."""
    w0(tmp_path)
    assert run(tmp_path, "bogus").returncode == 2
    assert run(tmp_path, "approve").returncode == 2


@pytest.mark.parametrize("state", ["scored", "approved", "verified", "final", "interview"])
def test_tc09_agent_refused(tmp_path: Path, state: str) -> None:
    """TC-09 human-only commands refused under CAREER_AGENT=1 with nothing changed."""
    if state == "scored":
        ws = w1(tmp_path)
    elif state == "approved":
        ws = setup_d(tmp_path)
    elif state == "verified":
        ws = verified(tmp_path)
    elif state == "final":
        ws = verified(tmp_path)
        ok(tmp_path, "final", "j1")
    else:
        ws = interview(tmp_path)
    before = snapshot(ws)
    for args in (
        ("approve", "j1"), ("verify", "j1"), ("final", "j1"), ("applied", "j1"),
        ("status", "j1", "WITHDRAWN"), ("status", "j1", "--note", "q"), ("status", "j1", "--loop-finished"),
    ):
        result = run(tmp_path, *args, agent=True)
        assert result.returncode == 2, (args, result.stderr)
    assert snapshot(ws) == before


def test_tc89_approve_keeps_opportunities_valid(tmp_path: Path) -> None:
    """TC-89 check opportunities passes after approve."""
    w1(tmp_path)
    ok(tmp_path, "approve", "j1")
    result = run(tmp_path, "check", "opportunities")
    assert result.returncode == 0, result.stdout + result.stderr


def test_tc90_gate_status(tmp_path: Path) -> None:
    """TC-90 gate status lists the SCORED row."""
    w1(tmp_path)
    result = run(tmp_path, "gate", "status")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "j1 Acme Data Engineer S4 C3 P2 G4\n"


def test_tc164_gate_status_na(tmp_path: Path) -> None:
    """TC-164 gate status prints n/a compensation."""
    row = csv_row("j1", "SCORED").replace(",2,Below target,", ",n/a,n/a: no salary shown,")
    w1(tmp_path, row)
    result = run(tmp_path, "gate", "status")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "j1 Acme Data Engineer S4 C3 Pn/a G4\n"


def test_tc91_approve(tmp_path: Path) -> None:
    """TC-91 approve sets APPROVED and logs the gate."""
    ws = w1(tmp_path)
    ok(tmp_path, "approve", "j1")
    assert rows(ws)[0]["status"] == "APPROVED"
    assert rows(ws)[0]["updated"] == "2026-12-07"
    assert "j1,approve,2026-12-07T00:00:00Z,human" in (ws / GATE_LOG).read_text(encoding="utf-8").splitlines()


def test_tc92_approve_twice(tmp_path: Path) -> None:
    """TC-92 second approve exits 2 and changes nothing."""
    ws = w1(tmp_path)
    ok(tmp_path, "approve", "j1")
    before = snapshot(ws)
    assert run(tmp_path, "approve", "j1").returncode == 2
    assert snapshot(ws) == before


def test_tc93_approve_unknown(tmp_path: Path) -> None:
    """TC-93 approve of an unknown id exits 2."""
    w1(tmp_path)
    assert run(tmp_path, "approve", "nope").returncode == 2


def test_tc94_gate_status_open_gates(tmp_path: Path) -> None:
    """TC-94 gate status lists gate-2 and gate-3 rows."""
    ws = w1(tmp_path, csv_row("j1", "SCORED"), csv_row("j2", "SCORED"), csv_row("j3", "SCORED"))
    ok(tmp_path, "approve", "j2")
    ok(tmp_path, "approve", "j3")
    drafts(ws, "j3")
    ok(tmp_path, "verify", "j3")
    result = run(tmp_path, "gate", "status")
    assert result.returncode == 0, result.stderr
    assert "gate-2 j2" in result.stdout.splitlines()
    assert "gate-3 j3" in result.stdout.splitlines()


def test_tc95_setup_d_passes(tmp_path: Path) -> None:
    """TC-95 check draft passes on setup D."""
    setup_d(tmp_path)
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize(
    ("bullet", "check"),
    [
        ("- Cut build time from 40 min to 12 min", "check 1"),
        ("- Cut build time from 40 min to 12 min [E-099]", "check 1"),
        ("- Cut build time from 40 min to 12 min [E-001] [E-003]", "check 1"),
        ("- Cut build time by 60% [E-001]", "check 2"),
    ],
)
def test_tc96_tc97_tc98_tc165_citations(tmp_path: Path, bullet: str, check: str) -> None:
    """TC-96, TC-97, TC-98, TC-165 bad citations and numbers fail with the bullet line."""
    text = resume(bullet1=bullet)
    setup_d(tmp_path, resume=text)
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 1
    assert f"resume.md:{line_no(text, bullet)}: {check}" in result.stdout.splitlines()


@pytest.mark.parametrize("name", ["resume", "pitch", "outreach"])
def test_tc100_confidential_term(tmp_path: Path, name: str) -> None:
    """TC-100 confidential term in any draft file fails check 3."""
    extra = "- Worked with ACME bank teams [E-003]" if name == "resume" else "Worked with ACME bank teams."
    text = resume(extra=extra) if name == "resume" else plain(name.title(), extra)
    setup_d(tmp_path, **{name: text})
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 1
    assert f"{name}.md:{line_no(text, extra)}: check 3" in result.stdout.splitlines()


def test_tc101_uncited_term(tmp_path: Path) -> None:
    """TC-101 uncited confidential term in pitch fails check 3."""
    extra = "I led Project X."
    text = plain("Pitch", extra)
    setup_d(tmp_path, pitch=text)
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 1
    assert f"pitch.md:{line_no(text, extra)}: check 3" in result.stdout.splitlines()


def test_tc102_generalised_missing(tmp_path: Path) -> None:
    """TC-102 missing generalised line fails check 3."""
    text = resume(generalised=False)
    setup_d(tmp_path, resume=text)
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 1
    assert f"resume.md:{line_no(text, BULLET2)}: check 3" in result.stdout.splitlines()


def test_tc104_header_pii(tmp_path: Path) -> None:
    """TC-104 real contact header fails check 4."""
    setup_d(tmp_path, resume=resume(header="Jane Doe | j@x.com | 9123"))
    result = run(tmp_path, "check", "draft", "j1")
    assert result.returncode == 1
    assert "resume.md:1: check 4" in result.stdout.splitlines()


def test_tc108_verify(tmp_path: Path) -> None:
    """TC-108 verify passes and moves to VERIFIED."""
    ws = setup_d(tmp_path)
    ok(tmp_path, "verify", "j1")
    assert status(ws) == "VERIFIED"
    assert any(line.startswith("j1,verify,") for line in (ws / GATE_LOG).read_text(encoding="utf-8").splitlines())


def test_tc109_verify_fails(tmp_path: Path) -> None:
    """TC-109 failing draft blocks verify with nothing written."""
    ws = setup_d(tmp_path, resume=resume(bullet1="- Cut build time"))
    before = snapshot(ws)
    assert run(tmp_path, "verify", "j1").returncode == 1
    assert snapshot(ws) == before


def test_tc110_verify_wrong_status(tmp_path: Path) -> None:
    """TC-110 verify on SCORED exits 2."""
    w1(tmp_path)
    assert run(tmp_path, "verify", "j1").returncode == 2


def test_tc111_tc113_final(tmp_path: Path) -> None:
    """TC-111, TC-113 final writes clean files and check pii passes."""
    ws = verified(tmp_path)
    ok(tmp_path, "final", "j1")
    for name in ("resume", "pitch", "outreach"):
        text = (ws / "outputs" / "j1" / f"{name}.final.md").read_text(encoding="utf-8")
        assert "[E-" not in text
        assert "## Changes for review" not in text
        assert text.split("\n")[0] == HEADER
    assert not list(ws.rglob("*.tmp"))
    assert status(ws) == "VERIFIED"
    result = run(tmp_path, "check", "pii")
    assert result.returncode == 0, result.stdout


def test_tc112_final_wrong_status(tmp_path: Path) -> None:
    """TC-112 final on APPROVED exits 2."""
    setup_d(tmp_path)
    assert run(tmp_path, "final", "j1").returncode == 2


def test_tc166_final_no_outreach(tmp_path: Path) -> None:
    """TC-166 final without outreach.md skips it."""
    ws = verified(tmp_path)
    (ws / "outputs" / "j1" / "outreach.md").unlink()
    ok(tmp_path, "final", "j1")
    folder = ws / "outputs" / "j1"
    assert (folder / "resume.final.md").is_file()
    assert (folder / "pitch.final.md").is_file()
    assert not (folder / "outreach.final.md").exists()


@pytest.mark.parametrize("name", ["resume.md", "pitch.md"])
@pytest.mark.parametrize("command", ["check", "verify", "final"])
def test_tc169_missing_draft(tmp_path: Path, name: str, command: str) -> None:
    """TC-169 missing required draft file fails with a missing line."""
    ws = verified(tmp_path) if command == "final" else setup_d(tmp_path)
    (ws / "outputs" / "j1" / name).unlink()
    before = snapshot(ws)
    args = ("check", "draft", "j1") if command == "check" else (command, "j1")
    result = run(tmp_path, *args)
    assert result.returncode == 1
    assert f"{name}: missing" in result.stdout.splitlines()
    assert snapshot(ws) == before
    assert not list(ws.rglob("*.final.md"))


def test_tc114_applied(tmp_path: Path) -> None:
    """TC-114 applied records the application."""
    ws = applied(tmp_path)
    assert status(ws) == "APPLIED"
    assert any(line.startswith("j1,applied,") for line in (ws / GATE_LOG).read_text(encoding="utf-8").splitlines())
    assert "| 2026-12-07 | j1 | applied | |" in (ws / FEEDBACK).read_text(encoding="utf-8").split("\n")


def test_tc115_applied_without_final(tmp_path: Path) -> None:
    """TC-115 applied without final exits 2 with nothing written."""
    ws = verified(tmp_path)
    before = snapshot(ws)
    assert run(tmp_path, "applied", "j1").returncode == 2
    assert snapshot(ws) == before


def test_tc116_interview(tmp_path: Path) -> None:
    """TC-116 APPLIED to INTERVIEW."""
    ws = interview(tmp_path)
    assert status(ws) == "INTERVIEW"
    assert "| 2026-12-07 | j1 | interview | |" in feedback_rows(ws)


def test_tc117_offer(tmp_path: Path) -> None:
    """TC-117 INTERVIEW to OFFER with amount."""
    ws = interview(tmp_path)
    ok(tmp_path, "status", "j1", "OFFER", "--amount", "SGD 160000")
    assert status(ws) == "OFFER"
    assert "| 2026-12-07 | j1 | offer | SGD 160000 |" in feedback_rows(ws)


def test_tc118_offer_needs_amount(tmp_path: Path) -> None:
    """TC-118 OFFER without amount exits 2."""
    ws = interview(tmp_path)
    before = snapshot(ws)
    assert run(tmp_path, "status", "j1", "OFFER").returncode == 2
    assert snapshot(ws) == before


@pytest.mark.parametrize("start", ["APPLIED", "INTERVIEW", "OFFER"])
def test_tc119_rejected(tmp_path: Path, start: str) -> None:
    """TC-119 REJECTED from APPLIED, INTERVIEW and OFFER."""
    ws = applied(tmp_path)
    if start != "APPLIED":
        ok(tmp_path, "status", "j1", "INTERVIEW")
    if start == "OFFER":
        ok(tmp_path, "status", "j1", "OFFER", "--amount", "SGD 160000")
    ok(tmp_path, "status", "j1", "REJECTED")
    assert status(ws) == "REJECTED"
    assert "| 2026-12-07 | j1 | rejected | |" in feedback_rows(ws)


def test_tc120_rejected_from_scored(tmp_path: Path) -> None:
    """TC-120 REJECTED from SCORED exits 2."""
    w1(tmp_path)
    assert run(tmp_path, "status", "j1", "REJECTED").returncode == 2


def test_tc121_withdrawn(tmp_path: Path) -> None:
    """TC-121 WITHDRAWN from APPLIED ok, from REJECTED refused."""
    ws = applied(tmp_path)
    ok(tmp_path, "status", "j1", "WITHDRAWN")
    assert status(ws) == "WITHDRAWN"
    other = tmp_path / "b"
    other.mkdir()
    ws2 = applied(other)
    ok(other, "status", "j1", "REJECTED")
    assert run(other, "status", "j1", "WITHDRAWN").returncode == 2
    assert status(ws2) == "REJECTED"


def test_tc122_loop_and_note(tmp_path: Path) -> None:
    """TC-122 loop-finished and note keep INTERVIEW."""
    ws = interview(tmp_path)
    ok(tmp_path, "status", "j1", "--loop-finished")
    ok(tmp_path, "status", "j1", "--note", "Explain CAP theorem")
    assert status(ws) == "INTERVIEW"
    fb = feedback_rows(ws)
    assert "| 2026-12-07 | j1 | loop-finished | |" in fb
    assert "| 2026-12-07 | j1 | missed-question | Explain CAP theorem |" in fb


def test_tc123_note_wrong_status(tmp_path: Path) -> None:
    """TC-123 note on APPLIED exits 2."""
    applied(tmp_path)
    assert run(tmp_path, "status", "j1", "--note", "x").returncode == 2


@pytest.mark.parametrize("start", ["SCORED", "NEW", "OFFER"])
def test_tc167_withdrawn_early(tmp_path: Path, start: str) -> None:
    """TC-167 WITHDRAWN from SCORED, NEW and OFFER."""
    if start == "OFFER":
        ws = interview(tmp_path)
        ok(tmp_path, "status", "j1", "OFFER", "--amount", "SGD 160000")
    else:
        ws = w1(tmp_path, csv_row("j1", start))
    ok(tmp_path, "status", "j1", "WITHDRAWN")
    assert status(ws) == "WITHDRAWN"
    assert "| 2026-12-07 | j1 | withdrawn | |" in feedback_rows(ws)
