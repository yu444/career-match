"""Unit tests for :mod:`career.pii` (guide §5, tests 1-9)."""

from __future__ import annotations

import pytest

from career import pii

NAMES = {name for name, _ in pii.PATTERNS}


def test_scan_phone_intl() -> None:
    assert pii.scan("call +44 20 7946 0958") == [(1, "phone")]
    assert pii.scan("+12125550142") == [(1, "phone")]


@pytest.mark.parametrize("text", ["6000 0000", "(212) 555-0142", "212-555-0142"])
def test_scan_phone_sg_local_and_us(text: str) -> None:
    assert pii.scan(text) == [(1, "phone")]


def test_scan_email() -> None:
    assert pii.scan("line one\nline two\njane@example.com") == [(3, "email")]


def test_scan_nric_and_ssn() -> None:
    """TC-40 NRIC and SSN are detected."""
    assert pii.scan("S1234567D") == [(1, "nric")]
    assert pii.scan("123-45-6789") == [(1, "ssn")]


def test_scan_home_address() -> None:
    """TC-41 home address is detected case-insensitively."""
    assert pii.scan("My Home Address is") == [(1, "home address")]


@pytest.mark.parametrize(
    "text", ["+44 20 7946 0958", "jane@example.com", "S1234567D", "123-45-6789", "my home address"]
)
def test_scan_never_returns_value(text: str) -> None:
    for line, name in pii.scan(text):
        assert isinstance(line, int)
        assert name in NAMES


@pytest.mark.parametrize(
    "text",
    [
        "2026-12-07",
        "EUR 120000-150000",
        "6000-7000",
        "12.3",
        "Cut build time from 40 min to 12 min",
        "- E-002 [confidential: Acme Bank | Project X | 12.3] ...",
        "https://example.com/x",
    ],
)
def test_scan_negatives(text: str) -> None:
    assert pii.scan(text) == []


def test_scan_placeholder_exempt() -> None:
    assert pii.scan("[NAME] | [EMAIL] | [PHONE]") == []
    assert pii.scan("[NAME] | [EMAIL] | [PHONE] jane@example.com") == [(1, "email")]


def test_scan_placeholder_exempt_ignores_surrounding_whitespace() -> None:
    """The exemption compares the stripped line, as the guide says."""
    assert pii.scan("  [NAME] | [EMAIL] | [PHONE]  ") == []


def test_scan_reports_each_pattern_once_per_line() -> None:
    """A line with two matches of one pattern yields one entry for that name."""
    assert pii.scan("jane@example.com and joe@example.com") == [(1, "email")]
    assert pii.scan("jane@example.com, +44 20 7946 0958") == [(1, "phone"), (1, "email")]


def test_scan_patterns_are_case_sensitive_except_home_address() -> None:
    """Only the home-address pattern ignores case."""
    assert pii.scan("s1234567d") == []
    assert pii.scan("jane@example.com".upper()) == [(1, "email")]
    assert pii.scan("HOME ADDRESS") == [(1, "home address")]


def test_check_compensation() -> None:
    assert pii.check_compensation("# State\n\n## Baseline\n") == []
    assert pii.check_compensation("## Baseline\n\n### Current compensation\n\nEUR 130000\n") == [
        (3, "### Current compensation")
    ]
    assert pii.check_compensation("### Current compensation\n\nEUR 120000-150000\n") == []
    assert pii.check_compensation("### Current compensation\n") == [(1, "### Current compensation")]
    assert pii.check_compensation("### Current compensation\n\n<!-- EUR 120000-150000 -->\n") == [
        (1, "### Current compensation")
    ]
