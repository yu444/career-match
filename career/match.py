"""Skill matching between a resume and one job description (UC-20)."""

from __future__ import annotations

import re
from pathlib import Path

from career import UsageError

SKILLS_FILE: Path = Path(__file__).with_name("skills.txt")
DEMO_RESUME: Path = Path(__file__).with_name("demo_resume.txt")
DEMO_JOB: Path = Path(__file__).with_name("demo_job.txt")


def load_skills() -> list[list[str]]:
    """Return one ``[display name, *aliases]`` per skill, in file order; fields keep their ``=`` and ``~`` markers."""
    skills: list[list[str]] = []
    for line in SKILLS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        skills.append([part.strip() for part in line.split("|")])
    return skills


def _field_pattern(field: str) -> str:
    """Return the regex text for one matchable field."""
    words = r"\s+".join(map(re.escape, field.removeprefix("=").split()))
    if not field.startswith("="):
        return words
    tail = r"(?!\s+(?:in|at)(?![^\W_]))" if field == "=Excel" else ""
    return f"(?-i:{words}){tail}"


def find(text: str, skills: list[list[str]]) -> list[str]:
    """Return the display names of the skills ``text`` names, by first appearance."""
    hits: list[tuple[int, str]] = []
    for names in skills:
        body = "|".join(_field_pattern(field) for field in names if not field.startswith("~"))
        pattern = rf"(?<![^\W_]|[+#.])(?:{body})(?![^\W_]|[+#]|\.[^\W_])"
        found = re.search(pattern, text, re.IGNORECASE)
        if found:
            hits.append((found.start(), names[0].lstrip("=~")))
    hits.sort(key=lambda hit: hit[0])
    return [name for _, name in hits]


def read_text(path: str) -> str:
    """Read a file as UTF-8 text, dropping a BOM; raise UsageError when it is not plain text."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise UsageError(f"cannot read as text: {path}") from None
    if b"\x00" in data:
        raise UsageError(f"cannot read as text: {path}") from None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UsageError(f"cannot read as text: {path}") from None
