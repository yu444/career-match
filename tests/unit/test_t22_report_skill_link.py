"""Unit tests for the phone page's feedback link (UC-21, T22)."""

from __future__ import annotations

import re
from pathlib import Path

from career import match

PAGE = Path(match.__file__).with_name("web") / "match.html"
URL = "https://github.com/yu444/career-match/issues"


def test_link_follows_the_two_notes() -> None:
    """The exact line with the link comes right after the second bottom note."""
    note = "<p>Add a missing skill to your resume only if you really have it.</p>"
    line = (
        f'<p>A skill missed or wrong? Report it at <a href="{URL}">github.com/yu444/career-match/issues</a>'
        " (a public page: do not paste your resume there).</p>"
    )
    assert f"{note}\n{line}\n</main>" in PAGE.read_text(encoding="utf-8")


def test_link_is_the_only_address_and_loads_nothing() -> None:
    """The page holds the address once and the CSP is unchanged."""
    page = PAGE.read_text(encoding="utf-8")
    assert re.findall(r"https?://[^\"'\s<>]+", page) == [URL]
    assert "content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'\"" in page
