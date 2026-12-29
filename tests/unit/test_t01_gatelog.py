"""Unit tests for :mod:`career.gatelog` (guide §5, tests 28-32b)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from career import gatelog


@pytest.fixture()
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")
    path = tmp_path / "ws"
    path.mkdir()
    yield path


def test_append_format(ws: Path) -> None:
    gatelog.append(ws, "j1", "approve")
    assert (ws / gatelog.FILE).read_text(encoding="utf-8") == "j1,approve,2026-12-07T00:00:00Z,human\n"


def test_append_idempotent(ws: Path) -> None:
    gatelog.append(ws, "j1", "approve")
    gatelog.append(ws, "j1", "approve")
    assert len(gatelog.events(ws)) == 1
    assert gatelog.has(ws, "j1", "approve")
    assert not gatelog.has(ws, "j1", "verify")


def test_missed_question_not_deduplicated(ws: Path) -> None:
    gatelog.append(ws, "j1", "missed-question")
    gatelog.append(ws, "j1", "missed-question")
    assert len(gatelog.events(ws)) == 2


def test_events_missing_file(ws: Path) -> None:
    assert gatelog.events(ws) == []
    assert not gatelog.has(ws, "j1", "approve")


def test_events_skips_blank_lines(ws: Path) -> None:
    (ws / gatelog.FILE).write_text(
        "\nj1,approve,2026-12-07T00:00:00Z,human\n\n", encoding="utf-8", newline=""
    )
    assert gatelog.events(ws) == [("j1", "approve", "2026-12-07T00:00:00Z", "human")]


def test_append_to_file_without_trailing_newline(ws: Path) -> None:
    (ws / gatelog.FILE).write_text("a,b,c,human", encoding="utf-8")
    gatelog.append(ws, "j1", "approve")
    assert len(gatelog.events(ws)) == 2


def test_append_missing_file_no_blank_line(ws: Path) -> None:
    gatelog.append(ws, "j1", "approve")
    assert (ws / gatelog.FILE).read_text(encoding="utf-8").startswith("j1,")


def test_append_id_with_comma(ws: Path) -> None:
    gatelog.append(ws, "a,b", "approve")
    text = (ws / gatelog.FILE).read_text(encoding="utf-8")
    assert text.startswith('"a,b",')
    assert gatelog.events(ws)[0][0] == "a,b"
    assert gatelog.has(ws, "a,b", "approve")
