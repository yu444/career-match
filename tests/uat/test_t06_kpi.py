"""UAT for T06: `career kpi` run as a real subprocess."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

FEEDBACK = "06_feedback_log.md"
BASE = date(2026, 10, 1)
NOT_INIT = "workspace not initialised: run career init"


def run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07")
    return subprocess.run(
        [sys.executable, "-m", "career", *args, "--workspace", str(tmp_path / "ws")],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


def init(tmp_path: Path) -> Path:
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    return tmp_path / "ws"


def row(day: date, ident: str, event: str, detail: str = "") -> str:
    return f"| {day.isoformat()} | {ident} | {event} | {detail} |"


def add(ws: Path, lines: list[str]) -> None:
    path = ws / FEEDBACK
    text = path.read_text(encoding="utf-8").rstrip("\n")
    path.write_text(text + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def kpi(tmp_path: Path) -> list[str]:
    result = run(tmp_path, "kpi")
    assert result.returncode == 0, result.stderr
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 4, lines
    return lines


def applied(count: int, interviews: set[int]) -> list[str]:
    lines = []
    for i in range(count):
        day = BASE + timedelta(days=i)
        lines.append(row(day, f"J-{i:03d}", "applied"))
        if i in interviews:
            lines.append(row(day + timedelta(days=1), f"J-{i:03d}", "interview"))
    return lines


@pytest.mark.parametrize("args", [("next",), ("check", "evidence"), ("kpi",)])
def test_tc07_uninitialised(tmp_path: Path, args: tuple[str, ...]) -> None:
    """TC-07 commands on an uninitialised workspace exit 3."""
    result = run(tmp_path, *args)
    assert result.returncode == 3
    assert result.stderr.strip() == NOT_INIT


def test_tc142_empty(tmp_path: Path) -> None:
    """TC-142 empty workspace prints four insufficient lines."""
    init(tmp_path)
    assert kpi(tmp_path) == [
        "KPI-1 Application-to-interview rate: insufficient data (n=0)",
        "KPI-2 Interview-to-offer rate: insufficient data (n=0)",
        "KPI-3 Gaps closed: insufficient data (n=0)",
        "KPI-4 Compensation uplift: insufficient data (n=0)",
    ]


def test_tc143_twenty_applied(tmp_path: Path) -> None:
    """TC-143 20 applied, 1 interview."""
    ws = init(tmp_path)
    add(ws, applied(20, {5}))
    assert kpi(tmp_path)[0] == "KPI-1 Application-to-interview rate: 5.0% (n=20) target 10.0%"


def test_tc168_start_rate_first_20(tmp_path: Path) -> None:
    """TC-168 target from the first 20 only."""
    ws = init(tmp_path)
    add(ws, applied(40, {3, 25, 30, 35, 39}))
    assert kpi(tmp_path)[0] == "KPI-1 Application-to-interview rate: 12.5% (n=40) target 10.0%"


def test_tc144_nineteen_applied(tmp_path: Path) -> None:
    """TC-144 19 applied is insufficient."""
    ws = init(tmp_path)
    add(ws, applied(19, {1}))
    assert kpi(tmp_path)[0] == "KPI-1 Application-to-interview rate: insufficient data (n=19)"


def interviews(start: int, count: int, first: date) -> list[str]:
    return [row(first + timedelta(days=i), f"I-{start + i:03d}", "interview") for i in range(count)]


def test_tc145_five_one_offer(tmp_path: Path) -> None:
    """TC-145 5 interviews, 1 offer, no review."""
    ws = init(tmp_path)
    add(ws, interviews(0, 5, BASE) + [row(date(2026, 10, 20), "I-000", "offer", "SGD 150000")])
    assert kpi(tmp_path)[1] == "KPI-2 Interview-to-offer rate: 20.0% (n=5) (before review: none)"


def test_tc145_four_interviews(tmp_path: Path) -> None:
    """TC-145 4 interviews is insufficient."""
    ws = init(tmp_path)
    add(ws, interviews(0, 4, BASE))
    assert kpi(tmp_path)[1] == "KPI-2 Interview-to-offer rate: insufficient data (n=4)"


def test_tc145_before_review(tmp_path: Path) -> None:
    """TC-145 rate before the latest review."""
    ws = init(tmp_path)
    add(ws, interviews(0, 5, BASE) + [row(date(2026, 10, 20), "I-002", "offer", "SGD 150000")]
        + interviews(5, 5, date(2026, 11, 22)))
    path = ws / FEEDBACK
    path.write_text(path.read_text(encoding="utf-8") + "\n## Review 2026-11-20\n\n- note\n", encoding="utf-8")
    line = kpi(tmp_path)[1]
    assert line == "KPI-2 Interview-to-offer rate: 10.0% (n=10) (before review: 20.0%)"
