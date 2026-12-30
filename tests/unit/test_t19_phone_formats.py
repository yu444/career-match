"""Unit tests for T19: phone formats in PII scanning (guide §5.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import commands, pii
from career.commands import cmd_check

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "value",
    [
        "212.555.0142",
        "212 555 0142",
        "+1 (212) 555-0142",
        "07700 900123",
        "020 7946 0958",
        "0161 496 0123",
        "+44 20 7946 0958",
        "+44 (0)20 7946 0958",
        "030 12345678",
        "06 12 34 56 78",
        "+49 30 12345678",
        "+33 6 12 34 56 78",
        "+34 612 34 56 78",
    ],
)
def test_new_formats_found(value: str) -> None:
    assert pii.scan(value) == [(1, "phone")]


@pytest.mark.parametrize(
    "value",
    [
        "+1 555 0142",
        "+12125550142",
        "6000 0000",
        "(212) 555-0142",
        "(212)555-0142",
        "212-555-0142",
    ],
)
def test_formats_from_before_still_found(value: str) -> None:
    assert pii.scan(value) == [(1, "phone")]


@pytest.mark.parametrize(
    "value",
    [
        "+1 212 555 0142",
        "+442079460958",
        "+44(0)20 7946 0958",
        "+44-20-7946-0958",
        "+123456789012345",
    ],
)
def test_international_variants_found(value: str) -> None:
    assert pii.scan(value) == [(1, "phone")]


@pytest.mark.parametrize(
    "value",
    [
        "3,020 7946 0958,x",
        "Tel.020 7946 0958",
        "Tel:+44 20 7946 0958.",
        "Call 020 7946 0958.",
        "|212.555.0142|",
    ],
)
def test_number_inside_text_found(value: str) -> None:
    assert pii.scan(value) == [(1, "phone")]


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-30",
        "30.12.2026",
        "2013 - 2023",
        "2013-2023",
        "EUR 60000-75000",
        "1.2.3",
        "10.0.19045.3803",
        "192.168.100.200",
        "10.1038/nature12373",
        "10.1145/3292500.3330701",
        "arXiv:2301.12345",
        "2301.01234v2",
        "+255%",
        "100 200 300",
    ],
)
def test_spec_non_phones_ignored(value: str) -> None:
    assert pii.scan(value) == []


@pytest.mark.parametrize(
    "value",
    [
        "10.1000/212.555.0142",
        "arXiv:2301.01234 567890",
        "212.555.0142.1",
        "+100 200 300",
        "100 200 3000",
        "1.2.3+20260101",
        "1.2.3+20260101120000",
        "+15 2026-12-30",
        "+15 30.12.2026",
        "212.555 0142",
        "1212 555 0142",
        "212 555 01423",
        "030 12345",
        "030 123456789",
        "00 12 34 56 78",
        "+1234567890123456",
    ],
)
def test_near_misses_ignored(value: str) -> None:
    assert pii.scan(value) == []


def test_non_phones_on_one_line_ignored() -> None:
    line = "2026-12-30 30.12.2026 2013 - 2023 EUR 60000-75000 192.168.100.200 +255% 100 200 300"
    assert pii.scan(line) == []


def test_line_number_and_one_entry_per_line() -> None:
    assert pii.scan("ok\n020 7946 0958 or 212 555 0142\n100 200 300") == [(2, "phone")]


def test_check_pii_does_not_print_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    (ws / "outputs" / "a.md").write_text("020 7946 0958\n", encoding="utf-8", newline="")
    capsys.readouterr()
    code = cmd_check(ws, "pii")
    captured = capsys.readouterr()
    assert code == 1
    assert "outputs/a.md:1: pii phone" in captured.out.splitlines()
    assert "7946" not in captured.out
    assert "7946" not in captured.err


def test_comment_ignored(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = tmp_path / "ws"
    commands.cmd_init(ws)
    (ws / "outputs" / "a.md").write_text("<!-- 020 7946 0958 -->\n", encoding="utf-8", newline="")
    capsys.readouterr()
    assert cmd_check(ws, "pii") == 0


@pytest.mark.parametrize("value", ["+44 (0)" * 10000, "0 1 " * 20000], ids=["international", "national"])
def test_long_line_is_fast(value: str) -> None:
    assert pii.scan(value) == []


def test_no_old_phone_numbers() -> None:
    old = ["9123" + " 4567", "9123" + "4567", "555-" + "1234"]
    files = sorted((ROOT / "tests" / "unit").rglob("*.py"))
    assert len(files) >= 20
    hits: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if any(value in line for value in old):
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
    assert not hits, "\n".join(hits)
