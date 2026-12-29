"""Unit tests for :mod:`career.ws` (guide §5, tests 6-21a)."""

from __future__ import annotations

from pathlib import Path

import pytest

from career import NotInitialised
from career import ws as ws_mod
from career.commands import cmd_init


def test_resolve_flag_beats_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_WORKSPACE", "a")
    assert ws_mod.resolve("b") == Path("b")


def test_resolve_env_beats_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_WORKSPACE", "a")
    assert ws_mod.resolve(None) == Path("a")
    assert ws_mod.resolve("") == Path("a")


def test_resolve_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CAREER_WORKSPACE", raising=False)
    assert ws_mod.resolve(None) == Path("workspace")
    monkeypatch.setenv("CAREER_WORKSPACE", "")
    assert ws_mod.resolve(None) == Path("workspace")


def test_require_init_ok(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    ws_mod.require_init(ws_path)


@pytest.mark.parametrize("name", [*ws_mod.FILES, *ws_mod.DIRS])
def test_require_init_missing_each_item(tmp_path: Path, name: str) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    target = ws_path / name
    if target.is_dir():
        target.rmdir()
    else:
        target.unlink()
    with pytest.raises(NotInitialised) as exc:
        ws_mod.require_init(ws_path)
    assert str(exc.value) == ws_mod.NOT_INITIALISED_MSG


@pytest.mark.parametrize("name", ["outputs", "inbox/jds"])
def test_require_init_dir_is_file(tmp_path: Path, name: str) -> None:
    ws_path = tmp_path / "ws"
    cmd_init(ws_path)
    target = ws_path / name
    target.rmdir()
    target.write_text("not a folder\n", encoding="utf-8")
    with pytest.raises(NotInitialised):
        ws_mod.require_init(ws_path)


def test_atomic_write_creates_and_replaces(tmp_path: Path) -> None:
    target = tmp_path / "f.md"
    ws_mod.atomic_write(target, "a\n")
    ws_mod.atomic_write(target, "b\n")
    assert target.read_text(encoding="utf-8") == "b\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_write_keeps_lf(tmp_path: Path) -> None:
    target = tmp_path / "f.md"
    ws_mod.atomic_write(target, "x\ny\n")
    assert target.read_bytes() == b"x\ny\n"


def test_atomic_write_no_trailing_newline_added(tmp_path: Path) -> None:
    target = tmp_path / "f.md"
    ws_mod.atomic_write(target, "no newline")
    assert target.read_bytes() == b"no newline"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_write_rename_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-11 a failed rename keeps the old content and removes the temp file."""
    target = tmp_path / "f.md"
    target.write_text("old\n", encoding="utf-8", newline="")

    def boom(src: str, dst: str) -> None:
        raise OSError("rename failed")

    monkeypatch.setattr(ws_mod.os, "replace", boom)
    with pytest.raises(OSError):
        ws_mod.atomic_write(target, "new\n")
    assert target.read_bytes() == b"old\n"
    assert not (tmp_path / "f.md.tmp").exists()


def test_atomic_write_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    existing = tmp_path / "existing.md"
    existing.write_text("old\n", encoding="utf-8", newline="")
    missing = tmp_path / "missing.md"
    original = Path.write_text

    def fail_after_write(self, data, encoding=None, errors=None, newline=None):
        original(self, data, encoding=encoding, errors=errors, newline=newline)
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", fail_after_write)
    with pytest.raises(OSError):
        ws_mod.atomic_write(existing, "new\n")
    with pytest.raises(OSError):
        ws_mod.atomic_write(missing, "new\n")
    assert existing.read_bytes() == b"old\n"
    assert not missing.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_clean_tmp(tmp_path: Path) -> None:
    ws_path = tmp_path / "ws"
    (ws_path / "outputs" / "j1").mkdir(parents=True)
    (ws_path / "03_opportunities.csv.tmp").write_text("a", encoding="utf-8")
    (ws_path / "outputs" / "j1" / "x.tmp").write_text("b", encoding="utf-8")
    (ws_path / "keep.md").write_text("c", encoding="utf-8")
    outside = tmp_path / "outside.tmp"
    outside.write_text("d", encoding="utf-8")
    ws_mod.clean_tmp(ws_path)
    assert not (ws_path / "03_opportunities.csv.tmp").exists()
    assert not (ws_path / "outputs" / "j1" / "x.tmp").exists()
    assert (ws_path / "keep.md").exists()
    assert outside.exists()


def test_clean_tmp_missing_ws(tmp_path: Path) -> None:
    ws_mod.clean_tmp(tmp_path / "missing")


def test_strip_comments_keeps_lines() -> None:
    stripped = ws_mod.strip_comments("a\n<!-- x\ny -->\nb")
    assert stripped == "a\n\n\nb"
    assert stripped.split("\n")[3] == "b"
    assert ws_mod.strip_comments("a <!-- x --> b") == "a  b"


def test_strip_comments_unclosed() -> None:
    assert ws_mod.strip_comments("a\n<!-- x\ny") == "a\n\n"


def test_sections_level2() -> None:
    text = "## A\nx\n### A1\n## B\n"
    level2 = ws_mod.sections(text, 2)
    assert list(level2) == ["A", "B"]
    assert level2["A"] == (1, "x\n### A1")
    assert level2["B"][0] == 4
    level3 = ws_mod.sections(text, 3)
    assert list(level3) == ["A1"]
    assert level3["A1"] == (3, "")


def test_sections_duplicate_first_wins() -> None:
    assert ws_mod.sections("## A\nfirst\n## A\nsecond\n", 2) == {"A": (1, "first")}


def test_sections_bad_level() -> None:
    with pytest.raises(ValueError):
        ws_mod.sections("## A\nx\n", 1)


def test_sections_ignores_preamble() -> None:
    assert ws_mod.sections("intro\n## A\nx", 2) == {"A": (2, "x")}
