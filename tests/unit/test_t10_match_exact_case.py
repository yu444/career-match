"""Unit tests for exact-case skill words and display-only names (UC-20, T10)."""

from __future__ import annotations

import pytest

from career import match


def test_list_holds_the_exact_case_lines() -> None:
    """The shipped list carries the four exact-case lines and the Swift display-only line."""
    skills = match.load_skills()
    for item in (
        ["React.js", "ReactJS", "React JS", "=React"],
        ["~Swift", "=Swift"],
        ["Shell scripting", "Bash scripting", "Bash script", "Bash scripts", "=Bash"],
        ["Microsoft Excel", "MS Excel", "=Excel"],
    ):
        assert item in skills


def test_every_skill_can_be_matched() -> None:
    """Every skill has a matchable field, and no field is empty once its marker is removed."""
    for names in match.load_skills():
        assert any(not name.startswith("~") for name in names), names
        for name in names:
            assert name.lstrip("=~"), names


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("React", ["React.js"]),
        ("Swift", ["Swift"]),
        ("Bash", ["Shell scripting"]),
        ("Excel", ["Microsoft Excel"]),
    ],
)
def test_exact_case_word_matches(text: str, expected: list[str]) -> None:
    """Each exact-case word matches its skill in its exact capitalisation."""
    assert match.find(text, match.load_skills()) == expected


@pytest.mark.parametrize("text", ["react", "REACT", "swift", "SWIFT", "bash", "BASH", "excel", "EXCEL"])
def test_other_case_does_not_match(text: str) -> None:
    """A different capitalisation does not match an exact-case field."""
    assert match.find(text, match.load_skills()) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("reactjs", ["React.js"]),
        ("BASH SCRIPTING", ["Shell scripting"]),
        ("ms excel", ["Microsoft Excel"]),
    ],
)
def test_plain_aliases_still_ignore_case(text: str, expected: list[str]) -> None:
    """Ordinary aliases without = keep ignoring case."""
    assert match.find(text, match.load_skills()) == expected


@pytest.mark.parametrize(
    "text",
    ["React.org", "React2", "Reactive", "SwiftUI", "Swift+", "#Swift", ".Bash", "Excel#"],
)
def test_exact_case_boundaries_block(text: str) -> None:
    """The usual boundaries block an exact-case field too."""
    assert match.find(text, match.load_skills()) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("React.", ["React.js"]),
        ("(React)", ["React.js"]),
        ("React/Python", ["React.js", "Python"]),
    ],
)
def test_exact_case_boundaries_allow(text: str, expected: list[str]) -> None:
    """Punctuation and slashes around an exact-case field still match."""
    assert match.find(text, match.load_skills()) == expected


@pytest.mark.parametrize(
    "text",
    ["Excel in teams", "Excel at sales", "Excel \r\n at sales", "Excel IN teams", "Excel in", "Excel at."],
)
def test_excel_before_in_or_at_is_blocked(text: str) -> None:
    """Excel followed by the next word in or at does not match."""
    assert match.find(text, match.load_skills()) == []


@pytest.mark.parametrize(
    "text",
    [
        "Excel inside",
        "Excel attached",
        "Excel and",
        "Excel, in teams",
        "Excel. At work",
        "Excel in teams. Excel",
        "Microsoft Excel in teams",
        "MS Excel at work",
    ],
)
def test_excel_otherwise_matches(text: str) -> None:
    """Excel matches unless the next whitespace-separated word is exactly in or at."""
    assert match.find(text, match.load_skills()) == ["Microsoft Excel"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("React in teams", ["React.js"]),
        ("Swift at work", ["Swift"]),
        ("Bash in CI", ["Shell scripting"]),
    ],
)
def test_in_or_at_rule_is_only_for_excel(text: str, expected: list[str]) -> None:
    """The in/at rule belongs to =Excel alone."""
    assert match.find(text, match.load_skills()) == expected


def test_display_only_name_is_never_matched() -> None:
    """A ~ field is never matched, and its skill still reports its display name without the marker."""
    assert match.find("Foo bar", [["~Foo", "=Bar"]]) == []
    assert match.find("Bar", [["~Foo", "=Bar"]]) == ["Foo"]


def test_display_name_never_shows_a_marker() -> None:
    """find strips = and ~ from every returned name, and each shipped skill is findable."""
    assert match.find("Foo", [["=Foo"]]) == ["Foo"]
    skills = match.load_skills()
    for names in skills:
        field = next(name for name in names if not name.startswith("~"))
        found = match.find(field.lstrip("="), skills)
        assert names[0].lstrip("=~") in found, names
        assert not any(name.startswith(("=", "~")) for name in found), found


def test_exact_field_with_a_space() -> None:
    """Whitespace inside an exact-case field matches any whitespace run but not different case."""
    assert match.find("Foo \n Bar", [["X", "=Foo Bar"]]) == ["X"]
    assert match.find("foo bar", [["X", "=Foo Bar"]]) == []


def test_exact_and_plain_alias_count_once() -> None:
    """A skill with both an exact and a plain alias counts once."""
    assert match.find("Bash, bash scripting", match.load_skills()) == ["Shell scripting"]


def test_react_native_also_names_react() -> None:
    """React Native also counts as React.js; lowercase react native does not."""
    assert match.find("React Native", match.load_skills()) == ["React.js", "React Native"]
    assert match.find("react native", match.load_skills()) == ["React Native"]
