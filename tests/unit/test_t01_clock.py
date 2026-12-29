"""Unit tests for :mod:`career.clock` (guide §5, tests 1-5a)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from career import UsageError, clock


class _FixedDateTime:
    """Stub for ``career.clock.datetime`` with a fixed ``now``."""

    @classmethod
    def now(cls, tz=None):
        assert tz is timezone.utc
        return datetime(2026, 12, 6, 23, 30, 5, 123000, tzinfo=timezone.utc)


def test_today_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")
    assert clock.today() == date(2026, 12, 7)


def test_today_utc_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CAREER_TODAY", raising=False)
    monkeypatch.setattr(clock, "datetime", _FixedDateTime)
    assert clock.today() == date(2026, 12, 6)


def test_today_empty_override_uses_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty ``CAREER_TODAY`` counts as unset (guide §4)."""
    monkeypatch.setenv("CAREER_TODAY", "")
    monkeypatch.setattr(clock, "datetime", _FixedDateTime)
    assert clock.today() == date(2026, 12, 6)


def test_today_bad_value_names_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-7")
    with pytest.raises(UsageError) as exc:
        clock.today()
    assert str(exc.value) == "bad CAREER_TODAY: 2026-12-7"


@pytest.mark.parametrize("value", ["2026-02-30", "07-12-2026", "2026-12-7", "x"])
def test_today_bad_value(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("CAREER_TODAY", value)
    with pytest.raises(UsageError):
        clock.today()


def test_utc_timestamp_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")
    assert clock.utc_timestamp() == "2026-12-07T00:00:00Z"


def test_utc_timestamp_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CAREER_TODAY", raising=False)
    monkeypatch.setattr(clock, "datetime", _FixedDateTime)
    assert clock.utc_timestamp() == "2026-12-06T23:30:05Z"


def test_utc_timestamp_empty_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "")
    monkeypatch.setattr(clock, "datetime", _FixedDateTime)
    assert clock.utc_timestamp() == "2026-12-06T23:30:05Z"
