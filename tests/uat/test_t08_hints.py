"""UAT for the first-time-user hints: the real CLI as a subprocess, hints on stderr only."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HEADER = (
    "id,company,title,source,url,skill_match,skill_reason,scope_alignment,scope_reason,"
    "compensation,compensation_reason,growth,growth_reason,status,updated\n"
)


def run(tmp_path: Path, *args: str, agent: bool = False, workspace: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07")
    if agent:
        env["CAREER_AGENT"] = "1"
    tail = ["--workspace", str(tmp_path / "ws")] if workspace else []
    return subprocess.run(
        [sys.executable, "-m", "career", *args, *tail],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


def init(tmp_path: Path) -> Path:
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    return tmp_path / "ws"


def add_row(ws: Path, ident: str, status: str) -> None:
    path = ws / "03_opportunities.csv"
    row = f"{ident},Acme,Engineer,manual,https://example.com/{ident},4,r,3,r,5,r,4,r,{status},2026-12-01\n"
    path.write_text(path.read_text(encoding="utf-8") + row, encoding="utf-8")


def test_tc177_no_command_shows_where_to_start(tmp_path: Path) -> None:
    """TC-177 no command prints the full help with a start-here part, exit 2."""
    result = run(tmp_path, workspace=False)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Start here:" in result.stderr
    assert "career next" in result.stderr
    assert "print the single next action" in result.stderr


def test_tc178_empty_states_say_what_to_do(tmp_path: Path) -> None:
    """TC-178 a fresh workspace explains each empty or one-word answer on stderr; stdout is unchanged."""
    ws = init(tmp_path)
    nxt = run(tmp_path, "next")
    assert nxt.stdout == "onboarding\n"
    assert "hint: " in nxt.stderr and "onboarding" in nxt.stderr
    gate = run(tmp_path, "gate", "status")
    assert gate.stdout == ""
    assert "nothing is waiting" in gate.stderr
    targets = run(tmp_path, "targets")
    assert targets.stdout == ""
    assert "no target companies" in targets.stderr
    imported = run(tmp_path, "import")
    assert imported.stdout == "added 0\n"
    assert str(ws / "inbox" / "jds") in imported.stderr
    kpi = run(tmp_path, "kpi")
    assert len(kpi.stdout.splitlines()) == 4
    assert "20 applications" in kpi.stderr
    fetch = run(tmp_path, "fetch", "ats")
    assert fetch.returncode == 1
    assert "market research" in fetch.stderr
    for result in (nxt, gate, targets, imported, kpi):
        assert result.returncode == 0, result.stderr


def test_tc179_gates_say_the_next_command(tmp_path: Path) -> None:
    """TC-179 gate status and each human command name the next command; an unknown id says where ids are."""
    ws = init(tmp_path)
    add_row(ws, "J-1", "SCORED")
    add_row(ws, "J-2", "APPROVED")
    add_row(ws, "J-3", "VERIFIED")
    gate = run(tmp_path, "gate", "status")
    assert gate.stdout == "J-1 Acme Engineer S4 C3 P5 G4\ngate-2 J-2\ngate-3 J-3\n"
    for text in ("career approve <id>", "career verify <id>", "career applied <id>", "S skill match"):
        assert text in gate.stderr, text
    approve = run(tmp_path, "approve", "J-1")
    assert approve.returncode == 0 and approve.stdout == ""
    assert "approved J-1" in approve.stderr and "career check draft J-1" in approve.stderr
    withdrawn = run(tmp_path, "status", "J-3", "WITHDRAWN")
    assert withdrawn.returncode == 0 and "J-3 is closed (withdrawn)" in withdrawn.stderr
    unknown = run(tmp_path, "approve", "nope")
    assert unknown.returncode == 2
    assert unknown.stderr.splitlines()[0] == "unknown id: nope"
    assert "career gate status" in unknown.stderr


def test_tc181_wrong_order_says_the_step_that_fits(tmp_path: Path) -> None:
    """TC-181 a command used at the wrong stage keeps its error and adds the command that fits the row."""
    ws = init(tmp_path)
    for ident, status in (("J-0", "NEW"), ("J-1", "SCORED"), ("J-2", "APPROVED"), ("J-3", "VERIFIED"), ("J-4", "APPLIED")):
        add_row(ws, ident, status)
    cases = (
        ("approve", "J-0", "J-0 is NEW; approve needs SCORED", "Ask the agent to score it"),
        ("verify", "J-1", "J-1 is SCORED; verify needs APPROVED", "career approve J-1"),
        ("final", "J-2", "J-2 is APPROVED; final needs VERIFIED", "career verify J-2"),
        ("approve", "J-3", "J-3 is VERIFIED; approve needs SCORED", "career applied J-3"),
        ("applied", "J-4", "J-4 is APPLIED; applied needs VERIFIED", "career status J-4 INTERVIEW"),
    )
    for command, ident, error, way in cases:
        result = run(tmp_path, command, ident)
        assert result.returncode == 2, (command, result.stderr)
        assert result.stdout == ""
        assert result.stderr.splitlines()[0] == error
        assert way in result.stderr, (command, result.stderr)
    draft = run(tmp_path, "check", "draft", "J-2")
    assert draft.returncode == 1
    assert draft.stdout == "resume.md: missing\npitch.md: missing\n"
    assert str(ws / "outputs" / "J-2") in draft.stderr and "career next" in draft.stderr
    verify = run(tmp_path, "verify", "J-2")
    assert verify.returncode == 1 and "career next" in verify.stderr
    again = run(tmp_path, "init")
    assert "Next: career next" in again.stderr


def test_tc182_help_explains_every_argument(tmp_path: Path) -> None:
    """TC-182 each command's --help says what its id and options mean."""
    def help_text(command: str) -> str:
        result = run(tmp_path, command, "--help", workspace=False)
        assert result.returncode == 0, result.stderr
        return " ".join(result.stdout.split())  # argparse wraps long help lines

    for command in ("approve", "verify", "final", "applied", "status"):
        assert "career gate status" in help_text(command), command
    status = help_text("status")
    for text in ("SGD 160000", "interview rounds are over", "could not answer"):
        assert text in status, text
    assert "check draft <id>" in help_text("check")


def test_tc180_agent_runs_get_no_hints(tmp_path: Path) -> None:
    """TC-180 with CAREER_AGENT=1 no hint line is printed and stdout is the same."""
    ws = init(tmp_path)
    add_row(ws, "J-1", "SCORED")
    for args, out in ((("next",), "onboarding\n"), (("gate", "status"), "J-1 Acme Engineer S4 C3 P5 G4\n")):
        result = run(tmp_path, *args, agent=True)
        assert result.returncode == 0
        assert result.stdout == out
        assert result.stderr == ""
    unknown = run(tmp_path, "check", "draft", "nope", agent=True)
    assert unknown.stderr == "unknown id: nope\n"
