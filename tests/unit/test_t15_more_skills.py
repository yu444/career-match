"""Unit tests for the skills added in T15 (UC-20)."""

from __future__ import annotations

import pytest

from career import match

NEW_SKILLS = [
    ["Accounts payable"],
    ["Accounts receivable"],
    ["Bank reconciliation"],
    ["Bookkeeping"],
    ["~GST", "=GST"],
    ["~Xero", "=Xero"],
    ["~SAP", "=SAP"],
    ["Month-end closing", "Month end closing"],
    ["Social media"],
    ["Content writing"],
    ["Copywriting"],
    ["~Canva", "=Canva"],
    ["Email marketing", "Email campaigns"],
    ["Data entry"],
    ["Microsoft Office", "MS Office"],
    ["Microsoft PowerPoint", "MS PowerPoint", "PowerPoint"],
    ["Calendar management"],
    ["Minute taking"],
    ["Lesson planning"],
    ["Classroom management"],
    ["Curriculum design", "Curriculum development"],
    ["Parent communication"],
    ["Patient care"],
    ["Medication administration"],
    ["Wound care", "Wound dressing"],
    ["~BCLS", "=BCLS", "Basic Cardiac Life Support"],
    ["Infection control"],
]

MATCHABLE_FIELDS = [
    (field.lstrip("="), names[0].lstrip("=~"))
    for names in NEW_SKILLS
    for field in names
    if not field.startswith("~")
]

PLAIN_FIELDS = [
    (field, names[0].lstrip("=~"))
    for names in NEW_SKILLS
    for field in names
    if not field.startswith(("=", "~"))
]


def _find(text: str) -> list[str]:
    return match.find(text, match.load_skills())


def test_list_holds_the_new_skills() -> None:
    """The last 27 skills equal the 27 lists from the guide, in order."""
    assert match.load_skills()[-27:] == NEW_SKILLS


@pytest.mark.parametrize(("text", "display"), MATCHABLE_FIELDS)
def test_new_name_or_alias_is_found(text: str, display: str) -> None:
    """Every matchable field of the 27 skills is found as its display name."""
    assert _find(text) == [display]


@pytest.mark.parametrize(("text", "display"), PLAIN_FIELDS)
def test_plain_fields_ignore_case(text: str, display: str) -> None:
    """Every plain new field matches in upper case and in lower case."""
    assert _find(text.upper()) == [display]
    assert _find(text.lower()) == [display]


@pytest.mark.parametrize(
    "text",
    ["gst", "Gst", "xero", "XERO", "sap", "Sap", "canva", "CANVA", "bcls", "Bcls"],
)
def test_exact_case_words_reject_other_case(text: str) -> None:
    """Exact-case words match only in their exact capitalisation."""
    assert _find(text) == []


@pytest.mark.parametrize(
    "text",
    ["SAPs", "GST2", "Xero.com", "#Canva", "BCLS+", "Month--end closing"],
)
def test_boundaries_block(text: str) -> None:
    """Text that fails a boundary rule finds nothing."""
    assert _find(text) == []


def test_boundaries_allow() -> None:
    """Boundary punctuation still lets the exact-case words match."""
    assert _find("(SAP) GST/Xero Canva. BCLS,") == ["SAP", "GST", "Xero", "Canva", "BCLS"]


def test_whitespace_and_repeats() -> None:
    """A space matches any run of whitespace and repeats give one result per skill."""
    text = "Month end\n closing; month-end  closing; data\tentry"
    assert _find(text) == ["Month-end closing", "Data entry"]


def test_powerpoint_is_not_powershell() -> None:
    """PowerPoint is found without matching PowerShell."""
    assert _find("PowerPoint and PowerShell") == ["Microsoft PowerPoint", "PowerShell"]
