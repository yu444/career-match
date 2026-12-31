"""Skill matching between a resume and one job description (UC-20)."""

from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from career import UsageError

DOCX_LIMIT = 10 * 1024 * 1024  # largest unpacked size, in bytes, that is read

_DOCX_CHARS: dict[str, str] = {"tab": "\t", "ptab": "\t", "br": "\n", "cr": "\n", "noBreakHyphen": "-"}

SKILLS_FILE: Path = Path(__file__).with_name("skills.txt")
DEMO_RESUME: Path = Path(__file__).with_name("demo_resume.txt")
DEMO_JOB: Path = Path(__file__).with_name("demo_job.txt")

# What must not follow an exact-case field (UC-20); the phone page holds the same rules.
_PANDA = r"\s+(?:(?:at|in)\s+(?:the\s+|a\s+)?(?:zoo|wild)|eat|eats|eating|and\s+bamboo)(?![^\W_])"
_NOT_AFTER: dict[str, str] = {
    "=Excel": r"\s+(?:in|at)(?![^\W_])",
    "=Spark": r"\s+(?:the|your|interest|joy|curiosity|creativity|ideas|conversations?|a\s+(?:conversation|love|passion))"
    r"(?![^\W_])",
    "=Looker": r"-on(?![^\W_])",
    "=pandas": _PANDA,
}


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
    tail = f"(?!{_NOT_AFTER[field]})" if field in _NOT_AFTER else ""
    if field == "=pandas":  # the library is also written with a capital, as at the start of a line
        words = "[Pp]andas"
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


class _WordText:
    """XML parser target that collects a Word document's visible text."""

    def __init__(self) -> None:
        self.parts: list[str] = []
        self.in_text = False

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ValueError("DOCTYPE is not allowed")

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        name = tag.rpartition("}")[2]
        self.in_text = name == "t"
        self.parts.append("\n" if name == "p" else _DOCX_CHARS.get(name, ""))

    def end(self, tag: str) -> None:
        self.in_text = False
        if tag.rpartition("}")[2] == "p":
            self.parts.append("\n")

    def data(self, text: str) -> None:
        if self.in_text:
            self.parts.append(text)

    def close(self) -> str:
        return "".join(self.parts)


def _docx_text(data: bytes) -> str:
    """Return the text of a .docx file's main part; any exception means it is not readable."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive, archive.open("word/document.xml") as part:
        xml = part.read(DOCX_LIMIT + 1)
    if len(xml) > DOCX_LIMIT:
        raise ValueError("document is too large")
    return ElementTree.fromstring(xml, parser=ElementTree.XMLParser(target=_WordText()))


def read_text(path: str) -> str:
    """Read a file as UTF-8 text or as a Word document; raise UsageError when it cannot be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise UsageError(f"cannot read as text: {path}") from None
    if path.lower().endswith(".docx"):
        # Broad on purpose: damaged zips and XML raise many different exception types, and none may escape.
        try:
            return _docx_text(data)
        except Exception:
            raise UsageError(f"cannot read as Word: {path}") from None
    if b"\x00" in data:
        raise UsageError(f"cannot read as text: {path}") from None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UsageError(f"cannot read as text: {path}") from None


def read_pasted() -> tuple[str, str]:
    """Read the resume, then the job description, from standard input (UC-20 Paste)."""
    sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")
    texts: list[str] = []
    for prompt, name in (("Paste your resume", "resume"), ("Paste the job description", "job description")):
        print(f"{prompt}, then type END on its own line:", file=sys.stderr)
        lines: list[str] = []
        for line in sys.stdin:
            if line.strip().upper() == "END":
                break
            lines.append(line)
        text = "".join(lines)
        if not text.strip():
            raise UsageError(f"nothing was pasted: {name}")
        texts.append(text)
    return texts[0], texts[1]
