"""Unit tests for :mod:`career.kpi` and ``commands.cmd_kpi`` (guide §5, TC-142..TC-148, TC-168)."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from career import NotInitialised, feedback, kpi
from career import ws as ws_mod
from career.__main__ import main
from career.commands import cmd_init, cmd_kpi

TODAY = date(2026, 12, 1)
BASE = date(2026, 10, 1)


def day(offset: int) -> date:
    """A date ``offset`` days after the fixture base date."""
    return BASE + timedelta(days=offset)


def jid(number: int) -> str:
    """A job id; ids are compared as strings only."""
    return f"J-{number:03d}"


def fb(ws: Path, rows: list[tuple], tail: str = "") -> None:
    """Write the feedback table (and an optional trailing review block)."""
    lines = ["# Feedback log", "", "| date | id | event | detail |", "|---|---|---|---|"]
    for row in rows:
        when, ident, event = row[:3]
        detail = row[3] if len(row) > 3 else ""
        lines.append(f"| {when} | {ident} | {event} | {detail} |")
    text = "\n".join(lines) + "\n"
    if tail:
        text += "\n" + tail
    (ws / feedback.FILE).write_text(text, encoding="utf-8", newline="")


def append(path: Path, text: str) -> None:
    """Append ``text`` to a file, keeping its line endings."""
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8", newline="")


def set_mtime(path: Path, when: datetime) -> None:
    """Set a file's modification time to the given UTC datetime."""
    stamp = when.timestamp()
    os.utime(path, (stamp, stamp))


def set_compensation(ws: Path, value: str) -> None:
    """Write a state file whose ``### Current compensation`` body is ``value``."""
    (ws / "01_state_and_roadmap.md").write_text(
        "# State and roadmap\n\n## Baseline\n\n### Current compensation\n\n"
        f"{value}\n\n## Roadmap\n\nRoadmap text\n",
        encoding="utf-8",
        newline="",
    )


def line(ws: Path, number: int) -> str:
    """The KPI line with index ``number`` (1-based)."""
    return kpi.report(ws, TODAY)[number - 1]


@pytest.fixture()
def ws(tmp_path: Path) -> Path:
    path = tmp_path / "ws"
    cmd_init(path)
    return path


def test_tc142_empty_all_insufficient(ws: Path) -> None:
    """TC-142 An initialised workspace reports four insufficient lines and no target."""
    lines = kpi.report(ws, TODAY)
    assert lines == [
        "KPI-1 Application-to-interview rate: insufficient data (n=0)",
        "KPI-2 Interview-to-offer rate: insufficient data (n=0)",
        "KPI-3 Gaps closed: insufficient data (n=0)",
        "KPI-4 Compensation uplift: insufficient data (n=0)",
    ]
    assert not any("target" in value for value in lines)


def test_kpi1_20_applied_one_interview(ws: Path) -> None:
    """TC-143 20 applied ids with one interview gives 5.0% and a 10.0% target."""
    rows = [(day(i), jid(i), "applied") for i in range(1, 21)]
    rows.append((day(25), jid(1), "interview"))
    fb(ws, rows)
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: 5.0% (n=20) target 10.0%"


def test_kpi1_19_applied(ws: Path) -> None:
    """TC-144 19 applied ids stay below the minimum."""
    fb(ws, [(day(i), jid(i), "applied") for i in range(1, 20)])
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: insufficient data (n=19)"


def test_kpi1_start_rate_first_20_only(ws: Path) -> None:
    """TC-168 The target uses only the first 20 applications by date."""
    rows = [(day(i), jid(i), "applied") for i in range(1, 41)]
    rows.append((day(45), jid(1), "interview"))
    rows.extend((day(46), jid(i), "interview") for i in range(21, 25))
    fb(ws, rows)
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: 12.5% (n=40) target 10.0%"


def test_kpi1_order_by_first_applied_date(ws: Path) -> None:
    """Applications are ordered by their first applied date, not by file order."""
    rows = [(day(i), jid(i), "applied") for i in range(40, 0, -1)]
    rows.extend((day(41), jid(i), "interview") for i in range(1, 5))
    fb(ws, rows)
    assert line(ws, 1).endswith("target 40.0%")


def test_kpi1_target_floor_8(ws: Path) -> None:
    """TC-143 variant With no interviews the target floor is 8.0%."""
    fb(ws, [(day(i), jid(i), "applied") for i in range(1, 21)])
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: 0.0% (n=20) target 8.0%"


def test_kpi1_interview_without_applied_ignored(ws: Path) -> None:
    """Interviews for ids without an application are not counted."""
    rows = [(day(i), jid(i), "applied") for i in range(1, 21)]
    rows.extend((day(30), jid(i), "interview") for i in range(100, 103))
    fb(ws, rows)
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: 0.0% (n=20) target 8.0%"


def test_tc148_distinct_ids(ws: Path) -> None:
    """TC-148 An id applied twice counts once; four duplicated interviews are still four ids."""
    rows = []
    for i in range(1, 21):
        rows.append((day(i), jid(i), "applied"))
        rows.append((day(i), jid(i), "applied"))
    for ident in (jid(1), jid(100), jid(101), jid(102)):
        rows.append((day(30), ident, "interview"))
        rows.append((day(31), ident, "interview"))
    fb(ws, rows)
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: 5.0% (n=20) target 10.0%"
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: insufficient data (n=4)"


def test_kpi2_five_one_offer_no_review(ws: Path) -> None:
    """TC-145a Five interviews with one offer is 20.0% and has no review yet."""
    rows = [(day(i), jid(i), "interview") for i in range(1, 6)]
    rows.append((day(6), jid(1), "offer"))
    fb(ws, rows)
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: 20.0% (n=5) (before review: none)"


def test_kpi2_four_interviews(ws: Path) -> None:
    """TC-145b Four interviews stay below the minimum."""
    fb(ws, [(day(i), jid(i), "interview") for i in range(1, 5)])
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: insufficient data (n=4)"


def test_kpi2_before_review_rate(ws: Path) -> None:
    """TC-145c The before-review rate counts only rows dated before the newest review."""
    rows = [(date(2026, 10, i), jid(i), "interview") for i in range(1, 6)]
    rows.extend((date(2026, 10, 10 + i), jid(i), "offer") for i in range(1, 3))
    rows.extend((date(2026, 11, 25 + i), jid(10 + i), "interview") for i in range(1, 6))
    fb(ws, rows, tail="## Review 2026-11-20\n")
    text = line(ws, 2)
    assert "(n=10)" in text
    assert text.endswith("(before review: 40.0%)")


def test_kpi2_before_review_insufficient(ws: Path) -> None:
    """TC-145 variant Four interviews before the review are insufficient there."""
    rows = [(date(2026, 11, 10 + i), jid(i), "interview") for i in range(1, 5)]
    rows.append((date(2026, 11, 21), jid(5), "interview"))
    fb(ws, rows, tail="## Review 2026-11-20\n")
    assert line(ws, 2).endswith("(before review: insufficient data)")


def test_kpi2_review_date_row_excluded(ws: Path) -> None:
    """A row dated exactly on the review date is not "before" it."""
    rows = [(date(2026, 11, 15 + i), jid(i), "interview") for i in range(1, 5)]
    rows.append((date(2026, 11, 20), jid(5), "interview"))
    fb(ws, rows, tail="## Review 2026-11-20\n")
    assert line(ws, 2).endswith("(before review: insufficient data)")


def test_kpi2_latest_review_used(ws: Path) -> None:
    """The newest review, not the oldest, sets the before-review cut-off."""
    rows = [(date(2026, 10, 5 + i), jid(i), "interview") for i in range(1, 6)]
    rows.extend((date(2026, 11, 5 + i), jid(10 + i), "interview") for i in range(1, 6))
    rows.append((date(2026, 11, 11), jid(11), "offer"))
    rows.append((date(2026, 11, 12), jid(12), "offer"))
    fb(ws, rows, tail="## Review 2026-11-01\n\nnotes\n\n## Review 2026-11-20\n")
    assert line(ws, 2).endswith("(before review: 20.0%)")


def test_tc146_gaps_closed(ws: Path) -> None:
    """TC-146 One of two gaps is closed in its file within 30 days of the review."""
    fb(
        ws,
        [],
        tail=(
            "## Review 2026-11-20\n\n"
            "- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n"
            "- gap: Practice system design -> 05_interview_prep.md\n"
        ),
    )
    append(ws / "01_state_and_roadmap.md", "Add Kubernetes evidence\n")
    set_mtime(ws / "01_state_and_roadmap.md", datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
    set_mtime(ws / "05_interview_prep.md", datetime(2026, 12, 25, 12, tzinfo=timezone.utc))
    assert line(ws, 3) == "KPI-3 Gaps closed: 50.0% (n=2)"


def test_kpi3_mtime_boundaries(ws: Path) -> None:
    """Day 30 counts; day 31 and the day before the review do not."""
    fb(ws, [], tail="## Review 2026-11-20\n\n- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n")
    path = ws / "01_state_and_roadmap.md"
    append(path, "Add Kubernetes evidence\n")
    for when, expected in (
        (datetime(2026, 12, 20, 12, tzinfo=timezone.utc), "100.0% (n=1)"),
        (datetime(2026, 12, 21, 12, tzinfo=timezone.utc), "0.0% (n=1)"),
        (datetime(2026, 11, 19, 12, tzinfo=timezone.utc), "0.0% (n=1)"),
    ):
        set_mtime(path, when)
        assert line(ws, 3) == f"KPI-3 Gaps closed: {expected}"


def test_kpi3_text_missing(ws: Path) -> None:
    """An in-window mtime does not close a gap whose text is absent."""
    fb(ws, [], tail="## Review 2026-11-20\n\n- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n")
    set_mtime(ws / "01_state_and_roadmap.md", datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
    assert line(ws, 3) == "KPI-3 Gaps closed: 0.0% (n=1)"


def test_kpi3_text_only_in_comment(ws: Path) -> None:
    """Gap text hidden in a comment does not count."""
    fb(ws, [], tail="## Review 2026-11-20\n\n- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n")
    path = ws / "01_state_and_roadmap.md"
    append(path, "<!-- Add Kubernetes evidence -->\n")
    set_mtime(path, datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
    assert line(ws, 3) == "KPI-3 Gaps closed: 0.0% (n=1)"


def test_kpi3_unknown_or_missing_file(ws: Path) -> None:
    """Gaps naming an unknown or deleted file are counted but never closed."""
    fb(
        ws,
        [],
        tail=(
            "## Review 2026-11-20\n\n"
            "- gap: Anything -> notes.md\n"
            "- gap: Anything else -> 02_market_research.md\n"
        ),
    )
    (ws / "02_market_research.md").unlink()
    assert line(ws, 3) == "KPI-3 Gaps closed: 0.0% (n=2)"


def test_kpi3_gap_outside_review_ignored(ws: Path) -> None:
    """A gap line before any review heading is not counted."""
    fb(ws, [], tail="- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n\n## Review 2026-11-20\n")
    assert line(ws, 3) == "KPI-3 Gaps closed: insufficient data (n=0)"


def test_kpi3_gap_without_arrow_ignored(ws: Path) -> None:
    """A gap line without `` -> `` is not a gap."""
    fb(ws, [], tail="## Review 2026-11-20\n\n- gap: Add Kubernetes evidence\n")
    assert line(ws, 3) == "KPI-3 Gaps closed: insufficient data (n=0)"


def test_tc147_comp_uplift(ws: Path) -> None:
    """TC-147 An SGD 150000 offer over a 100000-140000 baseline is 25.0%."""
    set_compensation(ws, "SGD 100000-140000")
    fb(ws, [(date(2026, 11, 1), jid(1), "offer", "SGD 150000")])
    assert line(ws, 4) == "KPI-4 Compensation uplift: 25.0% (n=1)"


def test_kpi4_latest_offer_used(ws: Path) -> None:
    """The latest offer by date wins, even when it is written first."""
    set_compensation(ws, "SGD 100000-140000")
    fb(
        ws,
        [
            (date(2026, 11, 10), jid(1), "offer", "SGD 150000"),
            (date(2026, 11, 1), jid(2), "offer", "SGD 130000"),
        ],
    )
    assert line(ws, 4) == "KPI-4 Compensation uplift: 25.0% (n=2)"


def test_kpi4_same_date_last_row_wins(ws: Path) -> None:
    """Two offers on one date: the later file row is the latest offer."""
    set_compensation(ws, "SGD 100000-140000")
    fb(
        ws,
        [
            (date(2026, 11, 1), jid(1), "offer", "SGD 108000"),
            (date(2026, 11, 1), jid(2), "offer", "SGD 150000"),
        ],
    )
    assert line(ws, 4) == "KPI-4 Compensation uplift: 25.0% (n=2)"


def test_kpi4_negative(ws: Path) -> None:
    """An offer below the midpoint prints a negative rate."""
    set_compensation(ws, "SGD 100000-140000")
    fb(ws, [(date(2026, 11, 1), jid(1), "offer", "SGD 108000")])
    assert line(ws, 4) == "KPI-4 Compensation uplift: -10.0% (n=1)"


@pytest.mark.parametrize(
    ("baseline", "detail"),
    [
        (None, "SGD 150000"),
        ("SGD 120000", "SGD 150000"),
        ("SGD 100000-140000", "USD 150000"),
        ("SGD 0-0", "SGD 150000"),
        ("SGD 100000-140000", "SGD lots"),
    ],
)
def test_kpi4_bad_inputs(ws: Path, baseline: str | None, detail: str) -> None:
    """Bad or mismatched amounts report insufficient data without raising."""
    if baseline is not None:
        set_compensation(ws, baseline)
    fb(ws, [(date(2026, 11, 1), jid(1), "offer", detail)])
    assert line(ws, 4) == "KPI-4 Compensation uplift: insufficient data (n=1)"


def test_kpi4_huge_amount(ws: Path) -> None:
    """A huge amount still formats as a finite percentage without raising."""
    set_compensation(ws, "SGD 100000-140000")
    fb(ws, [(date(2026, 11, 1), jid(1), "offer", "SGD 99999999999999999999")])
    text = line(ws, 4)
    assert text.startswith("KPI-4 Compensation uplift: ")
    assert "insufficient" not in text
    assert text.endswith("% (n=1)")


def test_kpi_bad_row_date_ignored(ws: Path) -> None:
    """A row whose date does not parse is ignored by every KPI."""
    fb(ws, [("2026-13-40", "J-1", "applied")])
    assert line(ws, 1) == "KPI-1 Application-to-interview rate: insufficient data (n=0)"
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: insufficient data (n=0)"
    assert line(ws, 4) == "KPI-4 Compensation uplift: insufficient data (n=0)"


def test_kpi2_bad_row_date_ignored(ws: Path) -> None:
    """An unparseable date is not counted as an interview by KPI-2 either."""
    fb(ws, [("2026-13-40", jid(1), "interview"), (day(1), jid(2), "interview")])
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: insufficient data (n=1)"


def test_kpi3_gap_after_other_heading_ignored(ws: Path) -> None:
    """Any other ``#``/``##`` heading ends a review section."""
    fb(
        ws,
        [],
        tail=(
            "## Review 2026-11-20\n\n"
            "- gap: Add Kubernetes evidence -> 01_state_and_roadmap.md\n\n"
            "## Notes\n\n"
            "- gap: Practice system design -> 05_interview_prep.md\n"
        ),
    )
    assert line(ws, 3) == "KPI-3 Gaps closed: 0.0% (n=1)"


def test_kpi3_last_arrow_splits_text_and_file(ws: Path) -> None:
    """The last `` -> `` separates the gap text from its target file."""
    fb(ws, [], tail="## Review 2026-11-20\n\n- gap: A -> B -> 01_state_and_roadmap.md\n")
    path = ws / "01_state_and_roadmap.md"
    append(path, "A -> B\n")
    set_mtime(path, datetime(2026, 11, 25, 12, tzinfo=timezone.utc))
    assert line(ws, 3) == "KPI-3 Gaps closed: 100.0% (n=1)"


def test_kpi_rounding(ws: Path) -> None:
    """Rates round to one decimal: 3/40 is 7.5%, 1/6 is 16.7%."""
    rows = [(day(i), jid(i), "applied") for i in range(1, 41)]
    rows.extend((day(41), jid(i), "interview") for i in range(1, 4))
    rows.extend((day(42), jid(i), "interview") for i in range(50, 53))
    rows.append((day(43), jid(1), "offer"))
    fb(ws, rows)
    assert "7.5% (n=40)" in line(ws, 1)
    assert line(ws, 2) == "KPI-2 Interview-to-offer rate: 16.7% (n=6) (before review: none)"


def test_cmd_kpi_uninitialised(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-07 ``kpi`` on an empty folder exits 3 with the not-initialised message."""
    with pytest.raises(NotInitialised):
        cmd_kpi(tmp_path)
    capsys.readouterr()
    assert main(["kpi", "--workspace", str(tmp_path)]) == 3
    assert capsys.readouterr().err == "workspace not initialised: run career init\n"


def test_cmd_kpi_writes_nothing(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``career kpi`` leaves every workspace file byte- and mtime-identical."""
    fb(ws, [(day(i), jid(i), "applied") for i in range(1, 21)])
    before = {
        name: ((ws / name).read_bytes(), (ws / name).stat().st_mtime_ns) for name in ws_mod.FILES
    }
    assert main(["kpi", "--workspace", str(ws)]) == 0
    after = {
        name: ((ws / name).read_bytes(), (ws / name).stat().st_mtime_ns) for name in ws_mod.FILES
    }
    assert after == before
    assert len(capsys.readouterr().out.splitlines()) == 4


def test_kpi_10000_rows(ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P-062 10,000 rows complete with a single ``feedback.rows`` call per report."""
    rows = []
    for i in range(5000):
        rows.append((day(i), f"J-{i:04d}", "applied"))
        rows.append((day(i), f"J-{i:04d}", "applied"))
    rows.extend((day(6000), f"J-{i:04d}", "interview") for i in range(500))
    fb(ws, rows)
    calls: list[Path] = []
    original = feedback.rows

    def counting(path: Path) -> list[dict[str, str]]:
        calls.append(path)
        return original(path)

    monkeypatch.setattr(feedback, "rows", counting)
    result = kpi.report(ws, TODAY)
    assert len(calls) == 1
    assert "10.0% (n=5000)" in result[0]
