"""The UC-18 KPI report: four read-only lines over the workspace files."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from career import feedback
from career import ws as ws_mod

STATE_FILE = "01_state_and_roadmap.md"
OFFER_RE = re.compile(r"([A-Z]{3}) (\d+)")
BASELINE_RE = re.compile(r"([A-Z]{3}) (\d+)-(\d+)")
REVIEW_RE = re.compile(r"^## Review (\d{4}-\d{2}-\d{2})\s*$")
HEADING_RE = re.compile(r"^#{1,2}\s")


def _row_date(row: dict[str, str]) -> date | None:
    """Return the row's date, or ``None`` when it does not parse."""
    try:
        return date.fromisoformat(row["date"])
    except ValueError:
        return None


def _read(ws: Path, name: str) -> str:
    """Return a workspace file's comment-stripped text; a missing file reads as empty."""
    path = ws / name
    if not path.is_file():
        return ""
    return ws_mod.strip_comments(path.read_text(encoding="utf-8", errors="replace"))


def _kpi1(rows: list[dict[str, str]]) -> str:
    """Application-to-interview rate and its target (UC-18.1)."""
    first_applied: dict[str, date] = {}
    interviewed: set[str] = set()
    for row in rows:
        when = _row_date(row)
        if when is None:
            continue
        if row["event"] == "applied":
            first_applied.setdefault(row["id"], when)
        elif row["event"] == "interview":
            interviewed.add(row["id"])
    applied = sorted(first_applied, key=first_applied.__getitem__)
    n = len(applied)
    if n < 20:
        return f"KPI-1 Application-to-interview rate: insufficient data (n={n})"
    matched = sum(1 for ident in applied if ident in interviewed)
    start = sum(1 for ident in applied[:20] if ident in interviewed) / 20
    target = max(0.08, 2 * start)
    return (
        f"KPI-1 Application-to-interview rate: {matched / n * 100:.1f}% (n={n}) "
        f"target {target * 100:.1f}%"
    )


def _kpi2(rows: list[dict[str, str]], reviews: list[date]) -> str:
    """Interview-to-offer rate, with the rate before the latest review (UC-18.2)."""
    interviewed: set[str] = set()
    offered: set[str] = set()
    for row in rows:
        if _row_date(row) is None:
            continue
        if row["event"] == "interview":
            interviewed.add(row["id"])
        elif row["event"] == "offer":
            offered.add(row["id"])
    n = len(interviewed)
    if n < 5:
        return f"KPI-2 Interview-to-offer rate: insufficient data (n={n})"
    count = len(interviewed & offered)
    line = f"KPI-2 Interview-to-offer rate: {count / n * 100:.1f}% (n={n})"
    if not reviews:
        return line + " (before review: none)"
    cutoff = max(reviews)
    before_interview: set[str] = set()
    before_offer: set[str] = set()
    for row in rows:
        when = _row_date(row)
        if when is None or when >= cutoff:
            continue
        if row["event"] == "interview":
            before_interview.add(row["id"])
        elif row["event"] == "offer":
            before_offer.add(row["id"])
    if len(before_interview) < 5:
        return line + " (before review: insufficient data)"
    before = len(before_interview & before_offer) / len(before_interview) * 100
    return line + f" (before review: {before:.1f}%)"


def _gaps(ws: Path) -> list[tuple[date, str, str]]:
    """Return ``(review date, gap text, target file)`` for every gap in a review section."""
    gaps: list[tuple[date, str, str]] = []
    review: date | None = None
    for line in _read(ws, feedback.FILE).split("\n"):
        stripped = line.strip()
        match = REVIEW_RE.match(stripped)
        if match is not None:
            try:
                review = date.fromisoformat(match.group(1))
            except ValueError:
                review = None
            continue
        if HEADING_RE.match(stripped):
            review = None
            continue
        if review is None or not stripped.startswith("- gap:") or " -> " not in stripped:
            continue
        body = stripped[len("- gap:"):]
        arrow = body.rfind(" -> ")
        gaps.append((review, body[:arrow].strip(), body[arrow + 4:].strip()))
    return gaps


def _gap_closed(ws: Path, review: date, text: str, name: str) -> bool:
    """A gap is closed when its target file gained the text within 30 days after the review."""
    if name not in ws_mod.FILES:
        return False
    path = ws / name
    if not path.is_file():
        return False
    if not any(text in line for line in _read(ws, name).split("\n")):
        return False
    modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date()
    return review <= modified <= review + timedelta(days=30)


def _kpi3(ws: Path) -> str:
    """Share of review gaps closed in their target file (UC-18.3)."""
    gaps = _gaps(ws)
    n = len(gaps)
    if n == 0:
        return "KPI-3 Gaps closed: insufficient data (n=0)"
    closed = sum(1 for review, text, name in gaps if _gap_closed(ws, review, text, name))
    return f"KPI-3 Gaps closed: {closed / n * 100:.1f}% (n={n})"


def _baseline(ws: Path) -> tuple[str, int, int] | None:
    """Return the ``(currency, low, high)`` of ``### Current compensation``, or ``None``."""
    section = ws_mod.sections(_read(ws, STATE_FILE), 3).get("Current compensation")
    if section is None:
        return None
    line = next((value.strip() for value in section[1].split("\n") if value.strip()), "")
    match = BASELINE_RE.fullmatch(line)
    if match is None:
        return None
    return match.group(1), int(match.group(2)), int(match.group(3))


def _kpi4(ws: Path, rows: list[dict[str, str]]) -> str:
    """Compensation uplift of the latest offer over the baseline midpoint (UC-18.4)."""
    offers: list[tuple[date, int, dict[str, str]]] = []
    for index, row in enumerate(rows):
        when = _row_date(row)
        if row["event"] == "offer" and when is not None:
            offers.append((when, index, row))
    n = len(offers)
    if n == 0:
        return "KPI-4 Compensation uplift: insufficient data (n=0)"
    insufficient = f"KPI-4 Compensation uplift: insufficient data (n={n})"
    latest = max(offers, key=lambda item: (item[0], item[1]))[2]["detail"]
    offer = OFFER_RE.fullmatch(latest)
    baseline = _baseline(ws)
    if offer is None or baseline is None:
        return insufficient
    currency, amount = offer.group(1), int(offer.group(2))
    base_currency, low, high = baseline
    if currency != base_currency:
        return insufficient
    midpoint = (low + high) / 2
    if midpoint == 0:
        return insufficient
    try:
        uplift = (amount / midpoint - 1) * 100
    except OverflowError:
        return insufficient
    return f"KPI-4 Compensation uplift: {uplift:.1f}% (n={n})"


def report(ws: Path, today: date) -> list[str]:
    """Return the four ``KPI-n`` lines in order; ``today`` is part of the HLD signature only."""
    rows = feedback.rows(ws)
    return [_kpi1(rows), _kpi2(rows, feedback.reviews(ws)), _kpi3(ws), _kpi4(ws, rows)]
