"""Unit tests for the UC-13 draft checks (guide §5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import UsageError, checks, commands, csvdb, transitions
from career import ws as ws_mod

EVIDENCE = (
    "# Master evidence\n"
    "\n"
    "- E-001 [public] Cut build time from 40 min to 12 min\n"
    "- E-002 [confidential: Acme Bank | Project X | 12.3] Built risk dashboard for Acme Bank used by 120 analysts\n"
    "- E-003 [public] Mentored two engineers\n"
)
HEADER = "[NAME] | [EMAIL] | [PHONE]"
ROW = {
    "id": "j1",
    "company": "Acme",
    "title": "Data Engineer",
    "source": "",
    "url": "",
    "skill_match": "4",
    "skill_reason": "Good Python fit",
    "scope_alignment": "3",
    "scope_reason": "Similar scope",
    "compensation": "2",
    "compensation_reason": "Below target",
    "growth": "4",
    "growth_reason": "Strong growth",
    "status": "SCORED",
    "updated": "2026-12-07",
}


@pytest.fixture(autouse=True)
def _fixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")
    monkeypatch.delenv("CAREER_AGENT", raising=False)


def write(ws: Path, rel: str, text: str) -> None:
    path = ws / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    ws_mod.atomic_write(path, text)


def line_of(text: str, needle: str) -> int:
    return text.split("\n").index(needle) + 1


def resume_text(
    extra: str | None = None,
    header: str = HEADER,
    generalised: bool = True,
) -> str:
    lines = [
        header,
        "",
        "# Resume",
        "",
        "- Cut build time from 40 min to 12 min [E-001]",
        "- Built a risk dashboard for a Tier-1 bank used by 120 analysts [E-002]",
        "",
    ]
    if extra is not None:
        lines.append(extra)
    lines.append("## Changes for review")
    if generalised:
        lines.append("- [E-002] generalised")
    return "\n".join(lines) + "\n"


def pitch_text(extra: str | None = None, first: str = HEADER) -> str:
    lines = [first, "", "# Pitch", ""]
    if extra is not None:
        lines.append(extra)
    lines.append("A short pitch.")
    return "\n".join(lines) + "\n"


def outreach_text(extra: str | None = None) -> str:
    lines = [HEADER, "", "# Outreach", ""]
    if extra is not None:
        lines.append(extra)
    lines.append("Hello.")
    return "\n".join(lines) + "\n"


def filled(base: Path) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    write(ws, "04_master_evidence.md", EVIDENCE)
    csvdb.write_rows(ws, [dict(ROW)])
    return ws


def draft_ws(base: Path) -> Path:
    """Setup D: an APPROVED row plus a clean resume, pitch and outreach."""
    ws = filled(base)
    transitions.approve(ws, "j1")
    write(ws, "outputs/j1/resume.md", resume_text())
    write(ws, "outputs/j1/pitch.md", pitch_text())
    write(ws, "outputs/j1/outreach.md", outreach_text())
    return ws


def test_tc99_numbers_normalise(tmp_path: Path) -> None:
    """TC-99 numbers normalise."""
    assert checks.numbers("1,200 users, 40% faster, 3.5x") == ["1200", "40", "3.5"]
    ws = draft_ws(tmp_path)
    write(ws, "04_master_evidence.md", EVIDENCE + "- E-004 [public] 1200 users at 40\n")
    write(ws, "outputs/j1/resume.md", resume_text(extra="- Grew to 1,200 users, 40% faster [E-004]"))
    assert checks.check_draft(ws, "j1") == []


def test_numbers_trailing_comma() -> None:
    assert checks.numbers("in 2024, we") == ["2024"]


def test_tc95_setup_d_passes(tmp_path: Path) -> None:
    """TC-95 setup D passes."""
    ws = draft_ws(tmp_path)
    assert checks.check_draft(ws, "j1") == []


def test_check1_bullet_without_token(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    bullet = "- Did things"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 1"]


def test_check1_unknown_id(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    bullet = "- Mentored engineers [E-099]"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 1"]


def test_tc165_two_tokens(tmp_path: Path) -> None:
    """TC-165 two citations on one bullet."""
    ws = draft_ws(tmp_path)
    bullet = "- Cut build time from 40 min to 12 min [E-001] [E-003]"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 1"]


def test_check1_token_not_at_end(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    bullet = "- Did [E-001] things"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 1"]


def test_check1_ignores_changes_section(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    assert not any(error.endswith("check 1") for error in checks.check_draft(ws, "j1"))


def test_tc98_number_not_in_evidence(tmp_path: Path) -> None:
    """TC-98 a number absent from the cited evidence fails check 2."""
    ws = draft_ws(tmp_path)
    bullet = "- Cut build time by 60% [E-001]"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 2"]


def test_tc103_word_boundary(tmp_path: Path) -> None:
    """TC-103 word boundary."""
    ws = draft_ws(tmp_path)
    write(ws, "04_master_evidence.md", EVIDENCE + "- E-005 [confidential: Acme] Internal note\n")
    write(ws, "outputs/j1/pitch.md", pitch_text(extra="Acmeville is a town."))
    assert checks.check_draft(ws, "j1") == []
    text = pitch_text(extra="We built for ACME bank.")
    write(ws, "outputs/j1/pitch.md", text)
    assert checks.check_draft(ws, "j1") == [f"pitch.md:{line_of(text, 'We built for ACME bank.')}: check 3"]


@pytest.mark.parametrize("name", ["pitch.md", "outreach.md"])
def test_check3_per_file(tmp_path: Path, name: str) -> None:
    ws = draft_ws(tmp_path)
    text = f"{HEADER}\n\n# {name}\n\nAcme Bank is the client.\n"
    write(ws, f"outputs/j1/{name}", text)
    assert checks.check_draft(ws, "j1") == [f"{name}:{line_of(text, 'Acme Bank is the client.')}: check 3"]


def test_check3_uncited_confidential_term(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    resume = f"{HEADER}\n\n# Resume\n\n- Cut build time from 40 min to 12 min [E-001]\n\n## Changes for review\n"
    write(ws, "outputs/j1/resume.md", resume)
    text = pitch_text(extra="Project X starts soon.")
    write(ws, "outputs/j1/pitch.md", text)
    assert checks.check_draft(ws, "j1") == [f"pitch.md:{line_of(text, 'Project X starts soon.')}: check 3"]


def test_tc102_generalised_missing(tmp_path: Path) -> None:
    """TC-102 a cited confidential bullet needs a generalised entry."""
    ws = draft_ws(tmp_path)
    bullet = "- Built a risk dashboard for a Tier-1 bank used by 120 analysts [E-002]"
    text = resume_text(generalised=False)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 3"]


def test_check4_header(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    write(ws, "outputs/j1/resume.md", resume_text(header="Jane Doe"))
    assert checks.check_draft(ws, "j1") == ["resume.md:1: check 4"]
    write(ws, "outputs/j1/resume.md", resume_text())
    write(ws, "outputs/j1/pitch.md", pitch_text(first="Jane Doe"))
    assert checks.check_draft(ws, "j1") == []


def test_check4_pii(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    text = resume_text(extra="Contact j@x.com")
    write(ws, "outputs/j1/resume.md", text)
    line = line_of(text, "Contact j@x.com")
    errors = checks.check_draft(ws, "j1")
    assert f"resume.md:{line}: check 4" in errors
    assert f"outputs/j1/resume.md:{line}: pii email" in errors


def test_tc105_slop_words(tmp_path: Path) -> None:
    """TC-105 slop words in each file."""
    cases = [
        ("resume.md", "We spearheaded it."),
        ("resume.md", "Delve into it."),
        ("pitch.md", "We spearheaded it."),
        ("pitch.md", "Delve into it."),
        ("outreach.md", "We spearheaded it."),
        ("outreach.md", "Delve into it."),
    ]
    builders = {"resume.md": resume_text, "pitch.md": pitch_text, "outreach.md": outreach_text}
    for index, (name, extra) in enumerate(cases):
        ws = draft_ws(tmp_path / str(index))
        text = builders[name](extra=extra)
        write(ws, f"outputs/j1/{name}", text)
        assert checks.check_draft(ws, "j1") == [f"{name}:{line_of(text, extra)}: check 5"]


def test_tc105_slop_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-105 slop word from the slop file."""
    ws = draft_ws(tmp_path)
    path = tmp_path / "extra_slop.txt"
    path.write_text("synergy\n\n", encoding="utf-8", newline="")
    monkeypatch.setattr(checks, "SLOP_FILE", path)
    text = pitch_text(extra="Synergy wins.")
    write(ws, "outputs/j1/pitch.md", text)
    assert checks.check_draft(ws, "j1") == [f"pitch.md:{line_of(text, 'Synergy wins.')}: check 5"]


def test_slop_word_boundary(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    write(ws, "outputs/j1/pitch.md", pitch_text(extra="testaments and delved"))
    assert checks.check_draft(ws, "j1") == []


def test_tc106_parse_safe(tmp_path: Path) -> None:
    """TC-106 parse-safe lines in each file."""
    builders = {"resume.md": resume_text, "pitch.md": pitch_text, "outreach.md": outreach_text}
    cases = ["| a | b |", "<b>x</b>", "![x](y)"]
    for name, builder in builders.items():
        for index, extra in enumerate(cases):
            ws = draft_ws(tmp_path / f"{name}-{index}")
            text = builder(extra=extra)
            write(ws, f"outputs/j1/{name}", text)
            assert checks.check_draft(ws, "j1") == [f"{name}:{line_of(text, extra)}: check 6"]


def test_tc107_pitch_outreach_scope(tmp_path: Path) -> None:
    """TC-107 pitch and outreach scope."""
    ws = draft_ws(tmp_path)
    write(ws, "outputs/j1/pitch.md", f"{HEADER}\n\n# Pitch\n\n- Grew revenue by 99%\n")
    outreach = outreach_text(extra="I am passionate about data.")
    write(ws, "outputs/j1/outreach.md", outreach)
    line = line_of(outreach, "I am passionate about data.")
    assert checks.check_draft(ws, "j1") == [f"outreach.md:{line}: check 5"]


def test_comments_ignored(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    write(ws, "outputs/j1/pitch.md", f"{HEADER}\n\n# Pitch\n\n<!-- spearheaded -->\n\nA pitch.\n")
    assert checks.check_draft(ws, "j1") == []


def test_tc169_missing_files(tmp_path: Path) -> None:
    """TC-169 missing resume or pitch."""
    ws = draft_ws(tmp_path)
    (ws / "outputs" / "j1" / "resume.md").unlink()
    errors = checks.check_draft(ws, "j1")
    assert "resume.md: missing" in errors
    assert not any(": check " in error for error in errors)
    other = draft_ws(tmp_path / "pitch")
    (other / "outputs" / "j1" / "pitch.md").unlink()
    errors = checks.check_draft(other, "j1")
    assert "pitch.md: missing" in errors
    assert not any(": check " in error for error in errors)


def test_outreach_optional(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    (ws / "outputs" / "j1" / "outreach.md").unlink()
    assert checks.check_draft(ws, "j1") == []


def test_cmd_check_draft_unknown_id(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    with pytest.raises(UsageError):
        commands.cmd_check_draft(ws, "nope")


def test_numbers_empty_and_guide_example() -> None:
    """numbers() drops empty results and strips commas and percent signs."""
    assert checks.numbers("1,200 and 40%") == ["1200", "40"]
    assert checks.numbers("no digits here") == []


def test_tc103_header_line_is_checked(tmp_path: Path) -> None:
    """TC-103 confidential terms are checked on the header line too."""
    ws = draft_ws(tmp_path)
    text = "Acme Bank | [EMAIL] | [PHONE]\n\n# Pitch\n\nA short pitch.\n"
    write(ws, "outputs/j1/pitch.md", text)
    assert checks.check_draft(ws, "j1") == ["pitch.md:1: check 3"]


def test_check3_generalised_must_be_in_changes_section(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    bullet = "- Built a risk dashboard for a Tier-1 bank used by 120 analysts [E-002]"
    text = f"{HEADER}\n\n# Resume\n\n{bullet}\n\n[E-002] generalised\n\n## Changes for review\n"
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 3"]


def test_check6_leading_spaces_table(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    extra = "  | not a table |"
    text = pitch_text(extra=extra)
    write(ws, "outputs/j1/pitch.md", text)
    assert checks.check_draft(ws, "j1") == [f"pitch.md:{line_of(text, extra)}: check 6"]


def test_check1_trailing_spaces_after_token(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    text = resume_text(extra="- Mentored two engineers [E-003]   ")
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == []


def test_check1_two_digit_token_is_not_a_citation(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    bullet = "- Mentored two engineers [E-01]"
    text = resume_text(extra=bullet)
    write(ws, "outputs/j1/resume.md", text)
    assert checks.check_draft(ws, "j1") == [f"resume.md:{line_of(text, bullet)}: check 1"]


def test_draft_errors_ordered_by_file_then_line_then_check(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    resume_bullet = "- Did things"
    resume = resume_text(extra=resume_bullet)
    write(ws, "outputs/j1/resume.md", resume)
    pitch_extra = "| passionate |"
    pitch = pitch_text(extra=pitch_extra)
    write(ws, "outputs/j1/pitch.md", pitch)
    assert checks.check_draft(ws, "j1") == [
        f"resume.md:{line_of(resume, resume_bullet)}: check 1",
        f"pitch.md:{line_of(pitch, pitch_extra)}: check 5",
        f"pitch.md:{line_of(pitch, pitch_extra)}: check 6",
    ]


def test_draft_missing_lists_required_files_only(tmp_path: Path) -> None:
    ws = draft_ws(tmp_path)
    (ws / "outputs" / "j1" / "outreach.md").unlink()
    assert checks.draft_missing(ws, "j1") == []
    (ws / "outputs" / "j1" / "resume.md").unlink()
    assert checks.draft_missing(ws, "j1") == ["resume.md: missing"]
