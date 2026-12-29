"""The gate log ``.gate_log`` (id, event, UTC timestamp, human)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from career import clock
from career import ws as ws_mod

FILE = ".gate_log"


def _text(ws: Path) -> str:
    path = ws / FILE
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def append(ws: Path, id: str, event: str) -> None:
    """Append one line unless the same (id, event) is already logged."""
    if event != "missed-question" and has(ws, id, event):
        return
    text = _text(ws)
    if text and not text.endswith("\n"):
        text += "\n"
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerow([id, event, clock.utc_timestamp(), "human"])
    ws_mod.atomic_write(ws / FILE, text + buffer.getvalue())


def events(ws: Path) -> list[tuple[str, str, str, str]]:
    """Return every logged line as a 4-tuple, in file order."""
    result: list[tuple[str, str, str, str]] = []
    for line in _text(ws).splitlines():
        if not line.strip():
            continue
        cells = next(csv.reader([line]))
        if len(cells) >= 4:
            result.append((cells[0], cells[1], cells[2], cells[3]))
    return result


def has(ws: Path, id: str, event: str) -> bool:
    """Return whether ``(id, event)`` is already logged."""
    return any(row[0] == id and row[1] == event for row in events(ws))
