"""PII scanning and compensation-format checks (UC-04, TC-40..TC-45, TC-161)."""

from __future__ import annotations

import re

from career import ws as ws_mod

PLACEHOLDER = "[NAME] | [EMAIL] | [PHONE]"
RANGE_RE = re.compile(r"[A-Z]{3} \d+-\d+")

_PHONE = re.compile(
    # Formats found since T02.
    r"(?<!\d)\+\d{1,3}[ -]?\d{3,4}[ -]?\d{4}(?!\d)"
    r"|(?<![\d-])[689]\d{3} \d{4}(?!\d)"
    r"|\(\d{3}\) ?\d{3}-\d{4}"
    r"|(?<![\d-])\d{3}-\d{3}-\d{4}(?![\d-])"
    # International, any grouping, 10 to 15 digits, optional (0); not a signed number before an ISO date.
    r"|(?<!\d)\+(?!\d{1,3} \d{4}-\d\d-\d\d(?!\d))\d(?:(?:[ -]?\(0\))?[ -]?\d){9,14}(?!\d)"
    # National: US with dots or spaces, then UK and EU numbers that start with 0.
    r"|(?<!\d)(?<!\d[./-])(?:"
    r"[2-9]\d\d([. ])[2-9]\d\d\1\d{4}"
    r"|0[1-9]\d \d{4} \d{4}"
    r"|0[1-9]\d\d \d{3} \d{4}"
    r"|0[1-9]\d{1,3} \d{6,8}"
    r"|0[1-9](?: \d\d){4}"
    r")(?!\d|\.\d)"
)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_NRIC = re.compile(r"\b[STFGM]\d{7}[A-Z]\b")
_SSN = re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])")
_HOME_ADDRESS = re.compile(r"\bhome address\b", re.IGNORECASE)

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("phone", _PHONE),
    ("email", _EMAIL),
    ("nric", _NRIC),
    ("ssn", _SSN),
    ("home address", _HOME_ADDRESS),
)
COMPENSATION_RULE = "### Current compensation"


def scan(text: str) -> list[tuple[int, str]]:
    """Return (line, pattern name) for each match, 1-based, never the value."""
    result: list[tuple[int, str]] = []
    for index, line in enumerate(text.split("\n"), 1):
        if line.strip() == PLACEHOLDER:
            continue
        for name, pattern in PATTERNS:
            if pattern.search(line):
                result.append((index, name))
    return result


def check_compensation(text: str) -> list[tuple[int, str]]:
    """Return the error for ``### Current compensation`` when it is not a range."""
    text = ws_mod.strip_comments(text)
    section = ws_mod.sections(text, 3).get("Current compensation")
    if section is None:
        return []
    line, body = section
    if RANGE_RE.fullmatch(body.strip()):
        return []
    return [(line, COMPENSATION_RULE)]
