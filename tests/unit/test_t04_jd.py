"""Unit tests for the JD import (:mod:`career.jd`, guide §5)."""

from __future__ import annotations

import builtins
from datetime import date
from pathlib import Path

import pytest

from career import checks, commands, csvdb, jd, route
from career import ws as ws_mod

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def _today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_TODAY", TODAY.isoformat())


def make_ws(base: Path) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    return ws


def inbox(ws: Path, name: str, text: str = "") -> Path:
    path = ws / "inbox" / "jds" / name
    path.write_text(text, encoding="utf-8", newline="")
    return path


def row(**changes: str) -> dict[str, str]:
    data = {name: "" for name in csvdb.COLUMNS}
    data.update(
        {
            "id": "j1",
            "company": "Acme",
            "title": "Data Engineer",
            "source": "ats",
            "url": "https://example.test/j1",
            "status": "SCORED",
            "updated": "2026-12-01",
        }
    )
    data.update(changes)
    return data


def filled_state_ws(base: Path) -> Path:
    """A workspace whose routing rules 1-3 pass."""
    ws = make_ws(base)
    state = ["# State and roadmap", "", "## Baseline", ""]
    for name in checks.BASELINE_HEADINGS:
        state.extend([f"### {name}", "", "Filled.", ""])
    state.extend(["## Roadmap", ""])
    for name in checks.ROADMAP_HEADINGS:
        state.extend([f"### {name}", "", "Filled.", ""])
    ws_mod.atomic_write(ws / checks.STATE_FILE, "\n".join(state))
    ws_mod.atomic_write(ws / checks.EVIDENCE_FILE, "# Master evidence\n\n- E-001 [public] Delivered a thing\n")
    ws_mod.atomic_write(
        ws / checks.RESEARCH_FILE,
        "# Market research\n\nLast refreshed: 2026-12-01\n\n## Role benchmarks\n\nData.\n",
    )
    return ws


def test_manual_file_row(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    inbox(ws, "foo-bar.md", "A plain job description.\n")

    assert jd.import_jds(ws) == (1, [])

    rows = csvdb.read_rows(ws)
    assert len(rows) == 1
    added = rows[0]
    assert added["id"] == "foo-bar"
    assert added["source"] == "manual"
    assert added["status"] == "NEW"
    assert added["company"] == ""
    assert added["title"] == ""
    assert added["url"] == ""
    assert added["updated"] == "2026-12-07"


def test_front_matter_row(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    inbox(
        ws,
        "acme.md",
        "---\nsource: ats\ncompany: Acme\ntitle: Data Engineer\nurl: https://example.test/1\n---\n\nBody\n",
    )

    assert jd.import_jds(ws) == (1, [])

    added = csvdb.read_rows(ws)[0]
    assert added["source"] == "ats"
    assert added["company"] == "Acme"
    assert added["title"] == "Data Engineer"
    assert added["url"] == "https://example.test/1"


def test_tc79_numbering(tmp_path: Path) -> None:
    """TC-79 two files with the same stem get the ids foo-bar and foo-bar-2."""
    ws = make_ws(tmp_path)
    inbox(ws, "foo-bar.md")
    inbox(ws, "foo-bar.txt")

    assert jd.import_jds(ws) == (2, [])

    assert [row["id"] for row in csvdb.read_rows(ws)] == ["foo-bar", "foo-bar-2"]


def test_unsupported_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = make_ws(tmp_path)
    (ws / "inbox" / "jds" / "a.pdf").write_bytes(b"pdf")
    (ws / "inbox" / "jds" / "b.docx").write_bytes(b"docx")

    def blocked(target: object) -> bool:
        return Path(target).suffix.lower() in (".pdf", ".docx")

    real_read_text = Path.read_text
    real_read_bytes = Path.read_bytes
    real_path_open = Path.open
    real_open = builtins.open

    def read_text(self: Path, *args: object, **kwargs: object) -> str:
        if blocked(self):
            raise AssertionError(f"opened {self}")
        return real_read_text(self, *args, **kwargs)  # type: ignore[arg-type]

    def read_bytes(self: Path) -> bytes:
        if blocked(self):
            raise AssertionError(f"opened {self}")
        return real_read_bytes(self)

    def path_open(self: Path, *args: object, **kwargs: object):
        if blocked(self):
            raise AssertionError(f"opened {self}")
        return real_path_open(self, *args, **kwargs)  # type: ignore[arg-type]

    def open_guard(file: object, *args: object, **kwargs: object):
        if blocked(file):
            raise AssertionError(f"opened {file}")
        return real_open(file, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(Path, "open", path_open)
    monkeypatch.setattr(builtins, "open", open_guard)

    assert jd.import_jds(ws) == (
        0,
        ["skipped a.pdf: unsupported format", "skipped b.docx: unsupported format"],
    )
    assert csvdb.read_rows(ws) == []


def test_non_utf8_txt_imported(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    (ws / "inbox" / "jds" / "x.txt").write_bytes(b"caf\xe9")

    assert jd.import_jds(ws) == (1, [])

    added = csvdb.read_rows(ws)[0]
    assert added["id"] == "x"
    assert added["source"] == "manual"


def test_crlf_front_matter_row(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    (ws / "inbox" / "jds" / "crlf.md").write_bytes(
        b"---\r\nsource: ats\r\ncompany: Acme\r\ntitle: Data Engineer\r\nurl: https://example.test/2\r\n---\r\n\r\nBody\r\n"
    )

    assert jd.import_jds(ws) == (1, [])

    added = csvdb.read_rows(ws)[0]
    assert added["source"] == "ats"
    assert added["company"] == "Acme"
    assert added["title"] == "Data Engineer"
    assert added["url"] == "https://example.test/2"


def test_rerun_adds_zero(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    inbox(ws, "foo.md", "Body\n")
    assert jd.import_jds(ws) == (1, [])
    before = (ws / csvdb.FILE).read_bytes()

    assert jd.import_jds(ws) == (0, [])
    assert (ws / csvdb.FILE).read_bytes() == before


def test_agrees_with_route_rule4(tmp_path: Path) -> None:
    ws = filled_state_ws(tmp_path)
    inbox(ws, "a.md")
    inbox(ws, "a.txt")
    inbox(ws, "a-2.md")

    assert jd.import_jds(ws) == (3, [])

    assert route.next_action(ws, TODAY) != "import career import"


def test_existing_rows_kept(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    original = row(id="j1", company="Kept Co", status="APPLIED")
    csvdb.write_rows(ws, [original])
    before = (ws / csvdb.FILE).read_bytes()
    inbox(ws, "j1.md", "Body\n")

    assert jd.import_jds(ws) == (0, [])
    assert csvdb.read_rows(ws) == [original]
    assert (ws / csvdb.FILE).read_bytes() == before


def test_cmd_import_prints(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = make_ws(tmp_path)
    inbox(ws, "foo.md", "Body\n")

    assert commands.cmd_import(ws) == 0
    assert capsys.readouterr().out.endswith("added 1\n")


def test_subfolder_ignored(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    nested = ws / "inbox" / "jds" / "nested"
    nested.mkdir()
    (nested / "inner.md").write_text("Body\n", encoding="utf-8")

    assert jd.import_jds(ws) == (0, [])
    assert csvdb.read_rows(ws) == []


def test_uppercase_suffix_skipped(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    (ws / "inbox" / "jds" / "A.PDF").write_bytes(b"pdf")

    assert jd.import_jds(ws) == (0, ["skipped A.PDF: unsupported format"])
    assert csvdb.read_rows(ws) == []


def test_empty_source_becomes_manual(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    inbox(ws, "x.md", "---\nsource: \ncompany: Acme\n---\n\nBody\n")

    assert jd.import_jds(ws) == (1, [])

    added = csvdb.read_rows(ws)[0]
    assert added["source"] == "manual"
    assert added["company"] == "Acme"


def test_unsupported_messages_sorted(tmp_path: Path) -> None:
    ws = make_ws(tmp_path)
    (ws / "inbox" / "jds" / "z.pdf").write_bytes(b"pdf")
    (ws / "inbox" / "jds" / "a.docx").write_bytes(b"docx")

    assert jd.import_jds(ws) == (
        0,
        ["skipped a.docx: unsupported format", "skipped z.pdf: unsupported format"],
    )
