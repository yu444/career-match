"""Gate approvals and status transitions (UC-11, UC-13, UC-14)."""

from __future__ import annotations

import re
from pathlib import Path

from career import UsageError, checks, clock, csvdb, feedback, gatelog
from career import ws as ws_mod

STATUS_SOURCES: dict[str, tuple[str, ...]] = {
    "INTERVIEW": ("APPLIED", "INTERVIEW"),
    "OFFER": ("INTERVIEW",),
    "REJECTED": ("APPLIED", "INTERVIEW", "OFFER"),
    "WITHDRAWN": ("NEW", "SCORED", "APPROVED", "VERIFIED", "APPLIED", "INTERVIEW", "OFFER"),
}
AMOUNT_RE = re.compile(r"[A-Z]{3} \d+")
_TOKEN_RE = re.compile(r"\s*\[E-\d{3,}\]")


def _find(ws: Path, id: str) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Return the CSV rows and the row for ``id``; an unknown id is a usage error."""
    rows = csvdb.read_rows(ws)
    for row in rows:
        if row["id"] == id:
            return rows, row
    raise UsageError(f"unknown id: {id}")


def _require(row: dict[str, str], allowed: tuple[str, ...], command: str) -> None:
    """Raise ``UsageError`` unless the row's status is one of ``allowed``."""
    if row["status"] not in allowed:
        raise UsageError(f"{row['id']} is {row['status']}; {command} needs {', '.join(allowed)}")


def _set_status(row: dict[str, str], status: str) -> None:
    row["status"] = status
    row["updated"] = clock.today().isoformat()


def gate_status_lines(ws: Path) -> list[str]:
    """Return one line per SCORED row, then the open gate-2 and gate-3 rows."""
    rows = csvdb.read_rows(ws)
    lines = [
        f"{row['id']} {row['company']} {row['title']} "
        f"S{row['skill_match']} C{row['scope_alignment']} "
        f"P{row['compensation']} G{row['growth']}"
        for row in rows
        if row["status"] == "SCORED"
    ]
    lines.extend(f"gate-2 {row['id']}" for row in rows if row["status"] == "APPROVED")
    lines.extend(f"gate-3 {row['id']}" for row in rows if row["status"] == "VERIFIED")
    return lines


def approve(ws: Path, id: str) -> None:
    """Log the approval and move a SCORED row to APPROVED (UC-11)."""
    rows, row = _find(ws, id)
    _require(row, ("SCORED",), "approve")
    gatelog.append(ws, id, "approve")
    _set_status(row, "APPROVED")
    csvdb.write_rows(ws, rows)


def verify(ws: Path, id: str) -> list[str]:
    """Run the draft checks and move a passing APPROVED row to VERIFIED (UC-13)."""
    rows, row = _find(ws, id)
    _require(row, ("APPROVED",), "verify")
    errors = checks.check_draft(ws, id)
    if errors:
        return errors
    gatelog.append(ws, id, "verify")
    _set_status(row, "VERIFIED")
    csvdb.write_rows(ws, rows)
    return []


def _final_text(text: str) -> str:
    """Remove comments, evidence tokens and the changes section from one draft."""
    lines = ws_mod.strip_comments(text).split("\n")
    kept: list[str] = []
    skipping = False
    for line in lines:
        stripped = line.strip()
        if stripped == checks.CHANGES_HEADING:
            skipping = True
            continue
        if skipping and stripped.startswith(("# ", "## ")):
            skipping = False
        if skipping:
            continue
        kept.append(line)
    cleaned = [_TOKEN_RE.sub("", line).rstrip() for line in kept]
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return "\n".join(cleaned) + "\n"


def final(ws: Path, id: str) -> list[str]:
    """Write the final draft files for a VERIFIED row; return missing-file lines (UC-13)."""
    _, row = _find(ws, id)
    _require(row, ("VERIFIED",), "final")
    missing = checks.draft_missing(ws, id)
    if missing:
        return missing
    folder = ws / "outputs" / id
    for name in checks.DRAFT_FILES:
        path = folder / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        ws_mod.atomic_write(path.with_name(path.stem + ".final.md"), _final_text(text))
    return []


def applied(ws: Path, id: str) -> None:
    """Log an application and move a VERIFIED row to APPLIED (UC-14)."""
    rows, row = _find(ws, id)
    _require(row, ("VERIFIED",), "applied")
    if not (ws / "outputs" / id / "resume.final.md").is_file():
        raise UsageError(f"{id} has no resume.final.md; run final first")
    gatelog.append(ws, id, "applied")
    feedback.append_row(ws, clock.today(), id, "applied", "")
    _set_status(row, "APPLIED")
    csvdb.write_rows(ws, rows)


def set_status(ws: Path, id: str, status: str, amount: str | None = None) -> None:
    """Log a status change, add its feedback row and move the CSV row (UC-14)."""
    if status not in STATUS_SOURCES:
        raise UsageError(f"unknown status: {status}")
    detail = ""
    if status == "OFFER":
        if amount is None or AMOUNT_RE.fullmatch(amount.strip()) is None:
            raise UsageError('OFFER needs --amount <CUR> <n>, e.g. --amount "SGD 160000"')
        detail = amount.strip()
    elif amount is not None:
        raise UsageError("--amount is only allowed with OFFER")
    rows, row = _find(ws, id)
    _require(row, STATUS_SOURCES[status], "status")
    gatelog.append(ws, id, f"status:{status}")
    feedback.append_row(ws, clock.today(), id, status.lower(), detail)
    _set_status(row, status)
    csvdb.write_rows(ws, rows)


def loop_finished(ws: Path, id: str) -> None:
    """Log a finished interview loop without changing the status (UC-14)."""
    _, row = _find(ws, id)
    _require(row, ("INTERVIEW",), "loop-finished")
    gatelog.append(ws, id, "loop-finished")
    feedback.append_row(ws, clock.today(), id, "loop-finished", "")


def note(ws: Path, id: str, text: str) -> None:
    """Log a missed interview question without changing the status (UC-14)."""
    if not text.strip():
        raise UsageError("--note needs a non-empty question")
    _, row = _find(ws, id)
    _require(row, ("INTERVIEW",), "note")
    gatelog.append(ws, id, "missed-question")
    feedback.append_row(ws, clock.today(), id, "missed-question", text)
