"""Unit tests for :mod:`career.feedback` (guide §5, tests 33-39b)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from career import UsageError, feedback
from career.commands import cmd_init


@pytest.fixture()
def ws(tmp_path: Path) -> Path:
    path = tmp_path / "ws"
    cmd_init(path)
    return path


def test_rows_empty_template(ws: Path) -> None:
    assert feedback.rows(ws) == []
    assert feedback.reviews(ws) == []


def test_append_row_and_read(ws: Path) -> None:
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "sent")
    assert feedback.rows(ws) == [{"date": "2026-12-07", "id": "j1", "event": "applied", "detail": "sent"}]


def test_append_row_idempotent(ws: Path) -> None:
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "sent")
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "sent")
    assert len(feedback.rows(ws)) == 1
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "other")
    assert len(feedback.rows(ws)) == 2


def test_append_row_bad_event(ws: Path) -> None:
    path = ws / feedback.FILE
    before = path.read_bytes()
    with pytest.raises(UsageError):
        feedback.append_row(ws, date(2026, 12, 7), "j1", "bogus", "x")
    assert path.read_bytes() == before


def test_detail_pipe_and_newline(ws: Path) -> None:
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "a|b\nc")
    assert feedback.rows(ws) == [{"date": "2026-12-07", "id": "j1", "event": "applied", "detail": "a/b c"}]
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "a|b\nc")
    assert len(feedback.rows(ws)) == 1


def test_detail_carriage_return(ws: Path) -> None:
    """A CR is normalised to a space, like an LF (guide §4)."""
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "a\rb")
    assert feedback.rows(ws) == [{"date": "2026-12-07", "id": "j1", "event": "applied", "detail": "a b"}]


def test_row_inserted_before_review(ws: Path) -> None:
    path = ws / feedback.FILE
    path.write_text(
        "# Feedback log\n\n| date | id | event | detail |\n|---|---|---|---|\n"
        "| 2026-11-01 | j0 | applied | old |\n\n## Review 2026-12-01\n\nnotes\n",
        encoding="utf-8",
        newline="",
    )
    feedback.append_row(ws, date(2026, 12, 2), "j1", "interview", "ok")
    assert [row["id"] for row in feedback.rows(ws)] == ["j0", "j1"]
    text = path.read_text(encoding="utf-8")
    assert text.index("| j1 |") < text.index("## Review 2026-12-01")
    assert feedback.reviews(ws) == [date(2026, 12, 1)]


def test_rows_ignore_commented_rows_and_bad_review(ws: Path) -> None:
    path = ws / feedback.FILE
    path.write_text(
        "# Feedback log\n\n<!--\n| x | y | z | w |\n-->\n"
        "| date | id | event | detail |\n|---|---|---|---|\n"
        "| 2026-12-01 | j1 | applied | sent |\n\n## Review 2026-13-01\n",
        encoding="utf-8",
        newline="",
    )
    assert feedback.rows(ws) == [{"date": "2026-12-01", "id": "j1", "event": "applied", "detail": "sent"}]
    assert feedback.reviews(ws) == []


def test_rows_skip_wrong_cell_count(ws: Path) -> None:
    path = ws / feedback.FILE
    path.write_text(
        "# Feedback log\n\n| date | id | event | detail |\n|---|---|---|---|\n"
        "| a | b | c |\n| a | b | c | d | e |\n"
        "| 2026-12-01 | j1 | applied | sent |\n",
        encoding="utf-8",
        newline="",
    )
    assert [row["id"] for row in feedback.rows(ws)] == ["j1"]


def test_append_row_no_table(ws: Path) -> None:
    path = ws / feedback.FILE
    path.write_text("# Feedback log\n", encoding="utf-8", newline="")
    feedback.append_row(ws, date(2026, 12, 7), "j1", "applied", "sent")
    assert path.read_text(encoding="utf-8") == (
        "# Feedback log\n| date | id | event | detail |\n|---|---|---|---|\n"
        "| 2026-12-07 | j1 | applied | sent |\n"
    )
    assert len(feedback.rows(ws)) == 1
