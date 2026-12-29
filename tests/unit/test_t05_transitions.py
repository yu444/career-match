"""Unit tests for :mod:`career.transitions` (guide §5)."""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest

from career import UsageError, commands, csvdb, feedback, gatelog, transitions
from career import ws as ws_mod

EVIDENCE = (
    "# Master evidence\n"
    "\n"
    "- E-001 [public] Cut build time from 40 min to 12 min\n"
    "- E-002 [confidential: Acme Bank | Project X | 12.3] Built risk dashboard for Acme Bank used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)
HEADER = "[NAME] | [EMAIL] | [PHONE]"
TODAY = "2026-12-07"
TIMESTAMP = "2026-12-07T00:00:00Z"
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
RESUME = (
    f"{HEADER}\n"
    "\n"
    "# Resume\n"
    "\n"
    "- Cut build time from 40 min to 12 min [E-001]\n"
    "- Built a risk dashboard for a Tier-1 bank used by 120 analysts [E-002]\n"
    "\n"
    "## Changes for review\n"
    "- [E-002] generalised\n"
)
PITCH = f"{HEADER}\n\n# Pitch\n\nA short pitch.\n"
OUTREACH = f"{HEADER}\n\n# Outreach\n\nHello.\n"


@pytest.fixture(autouse=True)
def _fixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", TODAY)
    monkeypatch.delenv("CAREER_AGENT", raising=False)


def row(**changes: str) -> dict[str, str]:
    data = dict(ROW)
    data.update(changes)
    return data


def write(ws: Path, rel: str, text: str) -> None:
    path = ws / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    ws_mod.atomic_write(path, text)


def filled(base: Path) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    write(ws, "04_master_evidence.md", EVIDENCE)
    csvdb.write_rows(ws, [row()])
    return ws


def set_row_status(ws: Path, status: str) -> None:
    rows = csvdb.read_rows(ws)
    rows[0]["status"] = status
    csvdb.write_rows(ws, rows)


def setup_d(base: Path) -> Path:
    """Setup D: an APPROVED row plus clean resume, pitch and outreach drafts."""
    ws = filled(base)
    transitions.approve(ws, "j1")
    write(ws, "outputs/j1/resume.md", RESUME)
    write(ws, "outputs/j1/pitch.md", PITCH)
    write(ws, "outputs/j1/outreach.md", OUTREACH)
    return ws


def snapshot(ws: Path) -> dict[str, bytes]:
    return {path.relative_to(ws).as_posix(): path.read_bytes() for path in sorted(ws.rglob("*")) if path.is_file()}


def test_gate_status_lines(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    rows = csvdb.read_rows(ws)
    rows.append(row(id="j2", status="APPROVED"))
    rows.append(row(id="j3", status="VERIFIED"))
    rows.append(row(id="j4", status="NEW"))
    rows.append(
        row(
            id="j5",
            title="Analyst",
            skill_match="3",
            scope_alignment="2",
            compensation="n/a",
            compensation_reason="n/a: no salary shown",
            growth="5",
        )
    )
    csvdb.write_rows(ws, rows)
    assert transitions.gate_status_lines(ws) == [
        "j1 Acme Data Engineer S4 C3 P2 G4",
        "j5 Acme Analyst S3 C2 Pn/a G5",
        "gate-2 j2",
        "gate-3 j3",
    ]


def test_approve_ok(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    transitions.approve(ws, "j1")
    result = csvdb.read_rows(ws)[0]
    assert result["status"] == "APPROVED"
    assert result["updated"] == TODAY
    assert gatelog.events(ws) == [("j1", "approve", TIMESTAMP, "human")]


def test_approve_wrong_status_and_unknown_id(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    transitions.approve(ws, "j1")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.approve(ws, "j1")
    assert snapshot(ws) == before
    with pytest.raises(UsageError):
        transitions.approve(ws, "nope")
    assert snapshot(ws) == before


def test_tc12_approve_kill_and_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-12 approve kill and rerun."""
    ws = filled(tmp_path)
    real = csvdb.write_rows
    state = {"calls": 0}

    def fail_once(ws_arg: Path, rows: list[dict[str, str]]) -> None:
        state["calls"] += 1
        if state["calls"] == 1:
            raise OSError("simulated kill")
        real(ws_arg, rows)

    monkeypatch.setattr(csvdb, "write_rows", fail_once)
    with pytest.raises(OSError):
        transitions.approve(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "SCORED"
    assert [event for event in gatelog.events(ws) if event[1] == "approve"] == [("j1", "approve", TIMESTAMP, "human")]
    transitions.approve(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "APPROVED"
    assert len([event for event in gatelog.events(ws) if event[1] == "approve"]) == 1


def test_verify_ok(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    assert transitions.verify(ws, "j1") == []
    assert csvdb.read_rows(ws)[0]["status"] == "VERIFIED"
    assert gatelog.has(ws, "j1", "verify")


def test_verify_failing_writes_nothing(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    write(ws, "outputs/j1/resume.md", RESUME.replace("[E-001]", ""))
    before = snapshot(ws)
    errors = transitions.verify(ws, "j1")
    assert any(error.endswith("check 1") for error in errors)
    assert snapshot(ws) == before
    assert csvdb.read_rows(ws)[0]["status"] == "APPROVED"


def test_verify_wrong_status(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.verify(ws, "j1")
    assert snapshot(ws) == before


def test_verify_missing_file(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    (ws / "outputs" / "j1" / "pitch.md").unlink()
    before = snapshot(ws)
    assert transitions.verify(ws, "j1") == ["pitch.md: missing"]
    assert snapshot(ws) == before


def test_final_transform(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    write(ws, "outputs/j1/pitch.md", PITCH + "\n<!-- internal note -->\n")
    assert transitions.verify(ws, "j1") == []
    assert csvdb.read_rows(ws)[0]["status"] == "VERIFIED"
    assert transitions.final(ws, "j1") == []
    folder = ws / "outputs" / "j1"
    for name in ("resume.final.md", "pitch.final.md", "outreach.final.md"):
        text = (folder / name).read_text(encoding="utf-8")
        assert "[E-" not in text
        assert "Changes for review" not in text
        assert "<!--" not in text
    assert (folder / "resume.final.md").read_text(encoding="utf-8").split("\n")[0] == HEADER
    assert not list(ws.rglob("*.tmp"))
    assert csvdb.read_rows(ws)[0]["status"] == "VERIFIED"


def test_final_wrong_status(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.final(ws, "j1")
    assert snapshot(ws) == before


def test_final_missing_file(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    assert transitions.verify(ws, "j1") == []
    (ws / "outputs" / "j1" / "resume.md").unlink()
    before = snapshot(ws)
    assert transitions.final(ws, "j1") == ["resume.md: missing"]
    assert snapshot(ws) == before
    assert not list((ws / "outputs" / "j1").glob("*.final.md"))


def test_applied_ok(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    assert transitions.verify(ws, "j1") == []
    assert transitions.final(ws, "j1") == []
    transitions.applied(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "APPLIED"
    assert gatelog.events(ws)[-1] == ("j1", "applied", TIMESTAMP, "human")
    assert feedback.rows(ws) == [{"date": TODAY, "id": "j1", "event": "applied", "detail": ""}]
    assert "| 2026-12-07 | j1 | applied | |" in (ws / "06_feedback_log.md").read_text(encoding="utf-8")


def test_applied_without_final(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    assert transitions.verify(ws, "j1") == []
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.applied(ws, "j1")
    assert snapshot(ws) == before


ALLOWED = [(source, target) for target, sources in transitions.STATUS_SOURCES.items() for source in sources]
DISALLOWED = [
    ("SCORED", "REJECTED"),
    ("REJECTED", "WITHDRAWN"),
    ("APPROVED", "INTERVIEW"),
    ("APPLIED", "OFFER"),
]


@pytest.mark.parametrize(("source", "target"), ALLOWED)
def test_set_status_allowed(tmp_path: Path, source: str, target: str) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, source)
    amount = "SGD 160000" if target == "OFFER" else None
    transitions.set_status(ws, "j1", target, amount)
    result = csvdb.read_rows(ws)[0]
    assert result["status"] == target
    assert result["updated"] == TODAY
    assert gatelog.has(ws, "j1", f"status:{target}")
    assert feedback.rows(ws) == [
        {"date": TODAY, "id": "j1", "event": target.lower(), "detail": amount or ""}
    ]


@pytest.mark.parametrize(("source", "target"), DISALLOWED)
def test_set_status_disallowed(tmp_path: Path, source: str, target: str) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, source)
    amount = "SGD 160000" if target == "OFFER" else None
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.set_status(ws, "j1", target, amount)
    assert snapshot(ws) == before


@pytest.mark.parametrize("amount", [None, "", "160000"])
def test_offer_bad_amount(tmp_path: Path, amount: str | None) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.set_status(ws, "j1", "OFFER", amount)
    assert snapshot(ws) == before


def test_offer_amount_ok(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    transitions.set_status(ws, "j1", "OFFER", "SGD 160000")
    assert feedback.rows(ws)[0]["detail"] == "SGD 160000"


def test_amount_with_other_status(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "APPLIED")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.set_status(ws, "j1", "REJECTED", "SGD 160000")
    assert snapshot(ws) == before


def test_loop_finished(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    transitions.loop_finished(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "INTERVIEW"
    assert gatelog.has(ws, "j1", "loop-finished")
    assert feedback.rows(ws) == [{"date": TODAY, "id": "j1", "event": "loop-finished", "detail": ""}]


def test_loop_finished_wrong_status(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "APPLIED")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.loop_finished(ws, "j1")
    assert snapshot(ws) == before


def test_note(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    transitions.note(ws, "j1", "Explain CAP theorem")
    assert csvdb.read_rows(ws)[0]["status"] == "INTERVIEW"
    assert gatelog.has(ws, "j1", "missed-question")
    assert feedback.rows(ws) == [
        {"date": TODAY, "id": "j1", "event": "missed-question", "detail": "Explain CAP theorem"}
    ]


def test_note_empty_text(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.note(ws, "j1", "  ")
    assert snapshot(ws) == before


def test_tc125_kill_and_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-125 kill and rerun completes the missing writes once."""
    real_write = csvdb.write_rows
    state = {"armed": False}

    def kill_once(ws_arg: Path, rows: list[dict[str, str]]) -> None:
        if state["armed"]:
            state["armed"] = False
            raise OSError("simulated kill")
        real_write(ws_arg, rows)

    monkeypatch.setattr(csvdb, "write_rows", kill_once)

    ws = setup_d(tmp_path / "verify")
    state["armed"] = True
    with pytest.raises(OSError):
        transitions.verify(ws, "j1")
    transitions.verify(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "VERIFIED"
    assert len([event for event in gatelog.events(ws) if event[1] == "verify"]) == 1

    ws = setup_d(tmp_path / "applied")
    transitions.verify(ws, "j1")
    transitions.final(ws, "j1")
    state["armed"] = True
    with pytest.raises(OSError):
        transitions.applied(ws, "j1")
    transitions.applied(ws, "j1")
    assert csvdb.read_rows(ws)[0]["status"] == "APPLIED"
    assert len([event for event in gatelog.events(ws) if event[1] == "applied"]) == 1
    assert len([item for item in feedback.rows(ws) if item["event"] == "applied"]) == 1

    ws = filled(tmp_path / "status")
    set_row_status(ws, "APPLIED")
    state["armed"] = True
    with pytest.raises(OSError):
        transitions.set_status(ws, "j1", "INTERVIEW")
    transitions.set_status(ws, "j1", "INTERVIEW")
    assert csvdb.read_rows(ws)[0]["status"] == "INTERVIEW"
    assert len([event for event in gatelog.events(ws) if event[1] == "status:INTERVIEW"]) == 1
    assert len([item for item in feedback.rows(ws) if item["event"] == "interview"]) == 1

    ws = setup_d(tmp_path / "final")
    transitions.verify(ws, "j1")
    real_atomic = ws_mod.atomic_write
    atomic_state = {"calls": 0, "armed": False}

    def atomic_kill_once(path: Path, text: str) -> None:
        atomic_state["calls"] += 1
        if atomic_state["armed"] and atomic_state["calls"] == 2:
            atomic_state["armed"] = False
            raise OSError("simulated kill")
        real_atomic(path, text)

    monkeypatch.setattr(ws_mod, "atomic_write", atomic_kill_once)
    atomic_state["calls"] = 0
    atomic_state["armed"] = True
    with pytest.raises(OSError):
        transitions.final(ws, "j1")
    transitions.final(ws, "j1")
    folder = ws / "outputs" / "j1"
    for name in ("resume.final.md", "pitch.final.md", "outreach.final.md"):
        assert (folder / name).is_file()
    assert not list(ws.rglob("*.tmp"))


def test_guard_refuses_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    approve_ws = filled(tmp_path / "approve")
    verify_ws = setup_d(tmp_path / "verify")
    final_ws = setup_d(tmp_path / "final")
    assert transitions.verify(final_ws, "j1") == []
    applied_ws = setup_d(tmp_path / "applied")
    assert transitions.verify(applied_ws, "j1") == []
    assert transitions.final(applied_ws, "j1") == []
    status_ws = filled(tmp_path / "status")
    set_row_status(status_ws, "INTERVIEW")
    monkeypatch.setenv("CAREER_AGENT", "1")
    calls = [
        (approve_ws, lambda ws: commands.cmd_approve(ws, "j1")),
        (verify_ws, lambda ws: commands.cmd_verify(ws, "j1")),
        (final_ws, lambda ws: commands.cmd_final(ws, "j1")),
        (applied_ws, lambda ws: commands.cmd_applied(ws, "j1")),
        (status_ws, lambda ws: commands.cmd_status(ws, "j1", "WITHDRAWN", None, False, None)),
    ]
    for ws, call in calls:
        before = snapshot(ws)
        with pytest.raises(UsageError):
            call(ws)
        assert snapshot(ws) == before


def test_cmd_status_argument_rules(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    before = snapshot(ws)
    with pytest.raises(UsageError):
        commands.cmd_status(ws, "j1", None, None, False, None)
    with pytest.raises(UsageError):
        commands.cmd_status(ws, "j1", "INTERVIEW", None, False, "x")
    with pytest.raises(UsageError):
        commands.cmd_status(ws, "j1", "INTERVIEW", "SGD 160000", False, None)
    assert snapshot(ws) == before


def test_feedback_empty_detail(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    feedback.append_row(ws, datetime.date(2026, 12, 7), "j1", "applied", "")
    text = (ws / feedback.FILE).read_text(encoding="utf-8")
    assert text.rstrip("\n").endswith("| applied | |")
    assert feedback.rows(ws) == [{"date": TODAY, "id": "j1", "event": "applied", "detail": ""}]
    feedback.append_row(ws, datetime.date(2026, 12, 7), "j1", "applied", "")
    assert (ws / feedback.FILE).read_text(encoding="utf-8") == text


def test_unknown_id_every_transition(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    before = snapshot(ws)
    calls = [
        lambda: transitions.approve(ws, "nope"),
        lambda: transitions.verify(ws, "nope"),
        lambda: transitions.final(ws, "nope"),
        lambda: transitions.applied(ws, "nope"),
        lambda: transitions.set_status(ws, "nope", "INTERVIEW"),
        lambda: transitions.loop_finished(ws, "nope"),
        lambda: transitions.note(ws, "nope", "Explain CAP theorem"),
    ]
    for call in calls:
        with pytest.raises(UsageError):
            call()
        assert snapshot(ws) == before


def test_set_status_unknown_status(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "APPLIED")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.set_status(ws, "j1", "GHOST")
    assert snapshot(ws) == before


def test_note_wrong_status(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "APPLIED")
    before = snapshot(ws)
    with pytest.raises(UsageError):
        transitions.note(ws, "j1", "Explain CAP theorem")
    assert snapshot(ws) == before


def test_loop_finished_and_note_leave_csv_untouched(tmp_path: Path) -> None:
    ws = filled(tmp_path)
    set_row_status(ws, "INTERVIEW")
    csv_path = ws / csvdb.FILE
    before = csv_path.read_bytes()
    transitions.loop_finished(ws, "j1")
    transitions.note(ws, "j1", "Explain CAP theorem")
    assert csv_path.read_bytes() == before


def test_final_keeps_drafts_and_rerun_overwrites(tmp_path: Path) -> None:
    ws = setup_d(tmp_path)
    assert transitions.verify(ws, "j1") == []
    folder = ws / "outputs" / "j1"
    draft_names = ("resume.md", "pitch.md", "outreach.md")
    final_names = ("resume.final.md", "pitch.final.md", "outreach.final.md")
    drafts = {name: (folder / name).read_bytes() for name in draft_names}
    assert transitions.final(ws, "j1") == []
    first = {name: (folder / name).read_bytes() for name in final_names}
    assert transitions.final(ws, "j1") == []
    second = {name: (folder / name).read_bytes() for name in final_names}
    assert second == first
    for name in draft_names:
        assert (folder / name).read_bytes() == drafts[name]
    for data in second.values():
        text = data.decode("utf-8")
        assert text.endswith("\n") and not text.endswith("\n\n")
        assert all(line == line.rstrip() for line in text.split("\n"))
    assert not list(folder.glob("*.tmp"))


def test_cmd_gate_status_prints(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = filled(tmp_path)
    capsys.readouterr()
    assert commands.cmd_gate_status(ws) == 0
    assert capsys.readouterr().out == "j1 Acme Data Engineer S4 C3 P2 G4\n"


def test_cmd_check_draft_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = setup_d(tmp_path)
    capsys.readouterr()
    assert commands.cmd_check_draft(ws, "j1") == 0
    assert capsys.readouterr().out == "ok\n"
    write(ws, "outputs/j1/resume.md", RESUME.replace("min [E-001]", "min"))
    assert commands.cmd_check_draft(ws, "j1") == 1
    assert "resume.md:5: check 1" in capsys.readouterr().out


def test_cmd_verify_and_final_exit_1_on_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = setup_d(tmp_path)
    write(ws, "outputs/j1/resume.md", RESUME.replace("min [E-001]", "min"))
    before = snapshot(ws)
    assert commands.cmd_verify(ws, "j1") == 1
    assert "resume.md:5: check 1" in capsys.readouterr().out
    assert snapshot(ws) == before

    other = setup_d(tmp_path / "final")
    assert transitions.verify(other, "j1") == []
    (other / "outputs" / "j1" / "pitch.md").unlink()
    before_other = snapshot(other)
    assert commands.cmd_final(other, "j1") == 1
    assert "pitch.md: missing" in capsys.readouterr().out
    assert snapshot(other) == before_other
