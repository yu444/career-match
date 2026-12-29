"""Workspace paths, atomic writes and Markdown helpers."""

from __future__ import annotations

import os
import re
from pathlib import Path

from career import NotInitialised

FILES: tuple[str, ...] = (
    "01_state_and_roadmap.md",
    "02_market_research.md",
    "03_opportunities.csv",
    "04_master_evidence.md",
    "05_interview_prep.md",
    "06_feedback_log.md",
)
DIRS: tuple[str, ...] = ("inbox/jds", "outputs")
DEFAULT = "workspace"
NOT_INITIALISED_MSG = "workspace not initialised: run career init"

_COMMENT_RE = re.compile(r"<!--.*?(?:-->|$)", re.S)


def resolve(flag: str | None) -> Path:
    """``--workspace`` > ``CAREER_WORKSPACE`` > ``workspace/``."""
    if flag:
        return Path(flag)
    value = os.environ.get("CAREER_WORKSPACE")
    if value:
        return Path(value)
    return Path(DEFAULT)


def require_init(ws: Path) -> None:
    """Raise ``NotInitialised`` when a required workspace item is missing."""
    for name in FILES:
        if not (ws / name).is_file():
            raise NotInitialised(NOT_INITIALISED_MSG)
    for name in DIRS:
        if not (ws / name).is_dir():
            raise NotInitialised(NOT_INITIALISED_MSG)


def atomic_write(path: Path, text: str) -> None:
    """Write ``text`` to a temporary file and move it over ``path``."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8", newline="")
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def clean_tmp(ws: Path) -> None:
    """Delete every ``*.tmp`` file under ``ws``; a missing folder is fine."""
    if not ws.is_dir():
        return
    for path in ws.rglob("*.tmp"):
        if path.is_file():
            path.unlink(missing_ok=True)


def strip_comments(text: str) -> str:
    """Remove ``<!-- -->`` blocks while keeping the line count unchanged."""
    return _COMMENT_RE.sub(lambda match: "\n" * match.group(0).count("\n"), text)


def sections(text: str, level: int) -> dict[str, tuple[int, str]]:
    """Map ``##``/``###`` heading text to (line number, body)."""
    if level not in (2, 3):
        raise ValueError("level must be 2 or 3")
    heading = re.compile(rf"^(#{{{level}}}) (.+?)\s*$")
    stop = re.compile(rf"^#{{1,{level}}} ")
    result: dict[str, tuple[int, str]] = {}
    lines = text.split("\n")
    index = 0
    while index < len(lines):
        match = heading.match(lines[index])
        if match is None:
            index += 1
            continue
        key = match.group(2).strip()
        end = index + 1
        while end < len(lines) and stop.match(lines[end]) is None:
            end += 1
        if key not in result:
            result[key] = (index + 1, "\n".join(lines[index + 1:end]))
        index = end
    return result
