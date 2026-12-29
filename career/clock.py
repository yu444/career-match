"""The only date and time source (UTC, overridable through ``CAREER_TODAY``)."""

from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone

from career import UsageError

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _override() -> str | None:
    value = os.environ.get("CAREER_TODAY")
    return value if value else None


def today() -> date:
    """Return today's UTC date (or the ``CAREER_TODAY`` override)."""
    value = _override()
    if value is None:
        return datetime.now(timezone.utc).date()
    if not DATE_PATTERN.fullmatch(value):
        raise UsageError(f"bad CAREER_TODAY: {value}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise UsageError(f"bad CAREER_TODAY: {value}") from None


def utc_timestamp() -> str:
    """Return ``YYYY-MM-DDTHH:MM:SSZ`` in UTC (midnight when overridden)."""
    if _override() is not None:
        return f"{today().isoformat()}T00:00:00Z"
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
