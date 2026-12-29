"""Unit tests for :mod:`career.csvdb` (guide §5, tests 22-27)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import UsageError, csvdb

TC04_HEADER = (
    "id,company,title,source,url,skill_match,skill_reason,scope_alignment,scope_reason,"
    "compensation,compensation_reason,growth,growth_reason,status,updated"
)


def test_columns_exact() -> None:
    assert ",".join(csvdb.COLUMNS) == TC04_HEADER
    assert csvdb.STATUSES == (
        "NEW",
        "SCORED",
        "APPROVED",
        "VERIFIED",
        "APPLIED",
        "INTERVIEW",
        "OFFER",
        "REJECTED",
        "WITHDRAWN",
    )


def test_roundtrip(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    rows = [
        {"id": "j1", "company": "Acme", "title": 'Engineer, "Senior"', "status": "NEW"},
        {"id": "j2", "company": "Beta"},
    ]
    csvdb.write_rows(ws_path, rows)
    read = csvdb.read_rows(ws_path)
    assert read[0]["title"] == 'Engineer, "Senior"'
    assert read[0]["company"] == "Acme"
    assert read[1]["id"] == "j2"
    assert read[1]["title"] == ""
    data = (ws_path / csvdb.FILE).read_bytes()
    assert data.endswith(b"\n")
    assert b"\r" not in data


def test_roundtrip_10000_rows(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    rows = [{"id": f"j{index}", "company": f"Company {index}"} for index in range(10_000)]
    csvdb.write_rows(ws_path, rows)
    read = csvdb.read_rows(ws_path)
    assert len(read) == 10_000
    assert [row["id"] for row in read] == [row["id"] for row in rows]


def test_header_only(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    csvdb.write_rows(ws_path, [])
    assert (ws_path / csvdb.FILE).read_bytes() == (TC04_HEADER + "\n").encode("utf-8")
    assert csvdb.read_rows(ws_path) == []


def test_read_missing_trailing_cells_are_empty(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    (ws_path / csvdb.FILE).write_text(TC04_HEADER + "\nj1\n", encoding="utf-8", newline="")
    row = csvdb.read_rows(ws_path)[0]
    assert row["id"] == "j1"
    assert row["updated"] == ""
    assert set(row) == set(csvdb.COLUMNS)


def test_bad_header(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    (ws_path / csvdb.FILE).write_text("id,company\n", encoding="utf-8")
    with pytest.raises(UsageError):
        csvdb.read_rows(ws_path)


def test_write_rows_unknown_key(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    ws_path.mkdir()
    csvdb.write_rows(ws_path, [{"id": "j1"}])
    before = (ws_path / csvdb.FILE).read_bytes()
    with pytest.raises(ValueError):
        csvdb.write_rows(ws_path, [{"id": "j1", "bogus": "x"}])
    assert (ws_path / csvdb.FILE).read_bytes() == before
