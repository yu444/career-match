"""UAT for T19: `career check pii` on the UC-04 phone formats, run as a real subprocess."""

from __future__ import annotations

from pathlib import Path

from test_t02_checks import check, w1

PHONES = [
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
]
NOT_PHONES = [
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
]


def test_tc210_phone_formats_reported(tmp_path: Path) -> None:
    """TC-210 every UC-04 phone format is reported without its value."""
    ws = w1(tmp_path)
    assert len(PHONES) == 13
    for number, value in enumerate(PHONES, start=1):
        (ws / f"phone_{number:02}.md").write_text(value + "\n", encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 1, result.stderr
    assert sorted(result.stdout.splitlines()) == [f"phone_{n:02}.md:1: pii phone" for n in range(1, 14)]
    output = result.stdout + result.stderr
    assert [value for value in PHONES if value in output] == []


def test_tc211_not_phone_numbers(tmp_path: Path) -> None:
    """TC-211 the UC-04 examples that are not phone numbers give no finding."""
    ws = w1(tmp_path)
    (ws / "not_phones.md").write_text("\n".join(NOT_PHONES) + "\n", encoding="utf-8")
    result = check(tmp_path, "pii")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "ok"
    assert result.stderr == ""
