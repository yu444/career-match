"""UC-02 next-action routing: the first matching rule, one line, writes nothing."""

from __future__ import annotations

import datetime
from pathlib import Path

from career import checks, csvdb, feedback, fetch
from career import ws as ws_mod

INBOX = "inbox/jds"
IMPORTABLE_SUFFIXES = (".md", ".txt")
FEEDBACK_APPLIED_THRESHOLD = 15


def _read(ws: Path, name: str) -> str:
    """Read one workspace file as UTF-8 without HTML comments, keeping line numbers."""
    return ws_mod.strip_comments((ws / name).read_text(encoding="utf-8", errors="replace"))


def _importable(ws: Path) -> list[Path]:
    """Return the regular ``.md``/``.txt`` files directly in ``inbox/jds/``."""
    folder = ws / INBOX
    if not folder.is_dir():
        return []
    return [path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMPORTABLE_SUFFIXES]


def _feedback_due(ws: Path) -> bool:
    """Return True when the UC-16 trigger holds (after the latest review)."""
    reviews = feedback.reviews(ws)
    latest = max(reviews) if reviews else None
    applied = 0
    loop_finished = False
    for row in feedback.rows(ws):
        try:
            row_date = datetime.date.fromisoformat(row["date"])
        except ValueError:
            continue
        if latest is not None and row_date <= latest:
            continue
        if row["event"] == "applied":
            applied += 1
        elif row["event"] == "loop-finished":
            loop_finished = True
    return applied >= FEEDBACK_APPLIED_THRESHOLD or loop_finished


def next_action(ws: Path, today: datetime.date, research: bool = False) -> str:
    """Return the single UC-02 line for the first matching rule."""
    state = _read(ws, checks.STATE_FILE)
    evidence = _read(ws, checks.EVIDENCE_FILE)
    research_text = _read(ws, checks.RESEARCH_FILE)
    prep_text = _read(ws, checks.PREP_FILE)
    rows = csvdb.read_rows(ws)

    top = ws_mod.sections(state, 2)
    baseline = top.get("Baseline")
    if baseline is None or not baseline[1].strip():
        return "onboarding"
    if not checks.parse_evidence(evidence):
        return "onboarding"
    roadmap = top.get("Roadmap")
    if roadmap is None or not roadmap[1].strip():
        return "roadmap"
    if research or checks.research_date_errors(research_text, today):
        return "market-research"

    known_ids = {row["id"] for row in rows}
    if any(ident not in known_ids for ident in fetch.assign_ids(_importable(ws))):
        return "import career import"
    if any(row["status"] == "NEW" for row in rows):
        return "score 03_opportunities.csv"

    outputs = ws / "outputs"
    for row in rows:
        if row["status"] == "APPROVED" and not (outputs / row["id"] / "resume.md").is_file():
            return f"draft outputs/{row['id']}/"
    for row in rows:
        if row["status"] == "VERIFIED" and not (outputs / row["id"] / "application_notes.md").is_file():
            return f"prepare-application outputs/{row['id']}/"

    prep_sections = ws_mod.sections(prep_text, 2)
    for row in rows:
        if row["status"] == "INTERVIEW" and f"Dossier {row['id']}" not in prep_sections:
            return "interview-prep 05_interview_prep.md"
    for row in rows:
        if row["status"] == "OFFER" and f"Offer {row['id']}" not in prep_sections:
            return "offer-prep 05_interview_prep.md"

    if _feedback_due(ws):
        return "feedback-review 06_feedback_log.md"
    if any(row["status"] == "SCORED" for row in rows):
        return "WAIT gate-1 career gate status"
    for row in rows:
        if row["status"] == "APPROVED":
            return f"WAIT gate-2 career check draft {row['id']}"
    for row in rows:
        if row["status"] == "VERIFIED":
            return f"WAIT gate-3 career applied {row['id']}"
    return "idle"
