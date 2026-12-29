"""The fixed opportunities CSV (UC-01)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from career import UsageError
from career import ws as ws_mod

FILE = "03_opportunities.csv"
COLUMNS: tuple[str, ...] = (
    "id",
    "company",
    "title",
    "source",
    "url",
    "skill_match",
    "skill_reason",
    "scope_alignment",
    "scope_reason",
    "compensation",
    "compensation_reason",
    "growth",
    "growth_reason",
    "status",
    "updated",
)
STATUSES: tuple[str, ...] = (
    "NEW",
    "SCORED",
    "APPROVED",
    "VERIFIED",
    "APPLIED",
    "INTERVIEW",
    "OFFER",
    "REJECTED",
    "WITHDRAWN",
)


def read_rows(ws: Path) -> list[dict[str, str]]:
    """Read every row; a header that is not ``COLUMNS`` is a ``UsageError``."""
    with open(ws / FILE, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise UsageError(f"{FILE}: header is not the fixed column list")
        return [{name: (row.get(name) or "") for name in COLUMNS} for row in reader]


def write_rows(ws: Path, rows: list[dict[str, str]]) -> None:
    """Write the header and ``rows`` atomically."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    ws_mod.atomic_write(ws / FILE, buffer.getvalue())
