"""Import inbox job descriptions as NEW CSV rows (UC-09)."""

from __future__ import annotations

from pathlib import Path

from career import clock, csvdb, fetch, route


def import_jds(ws: Path) -> tuple[int, list[str]]:
    """Add one ``NEW`` CSV row per unseen ``.md``/``.txt`` inbox file; return (added, messages)."""
    files = route._importable(ws)
    ids = fetch.assign_ids(files)
    rows = csvdb.read_rows(ws)
    existing = {row["id"] for row in rows}
    new_rows: list[dict[str, str]] = []
    for path, ident in zip(sorted(files, key=lambda item: item.name), ids):
        if ident in existing:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        front = fetch.parse_front_matter(text) or {}
        row = {name: "" for name in csvdb.COLUMNS}
        row["id"] = ident
        row["company"] = front.get("company", "")
        row["title"] = front.get("title", "")
        row["url"] = front.get("url", "")
        row["source"] = front.get("source") or "manual"
        row["status"] = "NEW"
        row["updated"] = clock.today().isoformat()
        new_rows.append(row)
        existing.add(ident)

    messages: list[str] = []
    folder = ws / route.INBOX
    if folder.is_dir():
        for path in sorted(folder.iterdir(), key=lambda item: item.name):
            if path.is_file() and path.suffix.lower() not in route.IMPORTABLE_SUFFIXES:
                messages.append(f"skipped {path.name}: unsupported format")

    if new_rows:
        csvdb.write_rows(ws, rows + new_rows)
    return len(new_rows), messages
