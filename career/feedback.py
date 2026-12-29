"""The feedback table in ``06_feedback_log.md``."""

from __future__ import annotations

import datetime
import re
from pathlib import Path

from career import UsageError
from career import ws as ws_mod

FILE = "06_feedback_log.md"
HEADER = "| date | id | event | detail |"
SEPARATOR = "|---|---|---|---|"
EVENTS = (
    "applied",
    "interview",
    "offer",
    "rejected",
    "withdrawn",
    "loop-finished",
    "missed-question",
)
CELLS = ("date", "id", "event", "detail")

_REVIEW_RE = re.compile(r"^## Review (\d{4}-\d{2}-\d{2})\s*$")
_SEPARATOR_CELL_RE = re.compile(r":?-+:?")


def _text(ws: Path) -> str:
    path = ws / FILE
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def _cells(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(_SEPARATOR_CELL_RE.fullmatch(cell) for cell in cells)


def rows(ws: Path) -> list[dict[str, str]]:
    """Return the table rows as dicts (comments and malformed lines ignored)."""
    result: list[dict[str, str]] = []
    for line in ws_mod.strip_comments(_text(ws)).split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = _cells(stripped)
        if tuple(cells) == CELLS or _is_separator(cells) or len(cells) != 4:
            continue
        result.append(dict(zip(CELLS, cells, strict=True)))
    return result


def append_row(ws: Path, date: datetime.date, id: str, event: str, detail: str) -> None:
    """Append one row, idempotently, directly after the last table line."""
    if event not in EVENTS:
        raise UsageError(f"unknown feedback event: {event}")
    clean = detail.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()
    row = {"date": date.isoformat(), "id": id, "event": event, "detail": clean}
    if row in rows(ws):
        return
    if row["detail"]:
        line = f"| {row['date']} | {row['id']} | {row['event']} | {row['detail']} |"
    else:
        line = f"| {row['date']} | {row['id']} | {row['event']} | |"
    text = _text(ws)
    visible = ws_mod.strip_comments(text).split("\n")
    last_table = None
    for index, visible_line in enumerate(visible):
        if visible_line.strip().startswith("|"):
            last_table = index
    raw_lines = text.split("\n")
    if last_table is not None:
        raw_lines.insert(last_table + 1, line)
        new_text = "\n".join(raw_lines)
    else:
        prefix = text if text.endswith("\n") or not text else text + "\n"
        new_text = f"{prefix}{HEADER}\n{SEPARATOR}\n{line}\n"
    ws_mod.atomic_write(ws / FILE, new_text)


def reviews(ws: Path) -> list[datetime.date]:
    """Return the dates of ``## Review YYYY-MM-DD`` headings, in file order."""
    result: list[datetime.date] = []
    for line in ws_mod.strip_comments(_text(ws)).split("\n"):
        match = _REVIEW_RE.match(line.strip())
        if match is None:
            continue
        try:
            result.append(datetime.date.fromisoformat(match.group(1)))
        except ValueError:
            continue
    return result
