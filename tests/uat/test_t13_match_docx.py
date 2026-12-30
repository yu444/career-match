"""UAT for UC-20 Word files: the real CLI as a subprocess, with .docx files built by the test."""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

RESUME = "Built Python services with SQL and docker."
JOB = "We need Python, SQL, Docker, Kubernetes and AWS."
RESULT = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"

DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
RESUME_BODY = (
    "<w:p><w:r><w:t>Built Py</w:t></w:r>"
    '<w:r><w:t xml:space="preserve">thon services with</w:t></w:r></w:p>'
    "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>SQL</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    "<w:p><w:r><w:t>and</w:t><w:tab/><w:t>docker.</w:t></w:r></w:p>"
)


def run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_WORKSPACE=str(tmp_path / "ws"))
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


def document(body: str) -> str:
    """Return a Word main part, without the XML declaration, that holds ``body``."""
    return (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )


def write_docx(path: Path, xml: str, part: str = "word/document.xml") -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(part, xml.encode("utf-8"))


def test_tc198_word_files_match_like_text(tmp_path: Path) -> None:
    """TC-198 a Word resume (.docx or .DOCX) or job file gives the same three lines as plain text."""
    (tmp_path / "r.txt").write_text(RESUME, encoding="utf-8")
    (tmp_path / "j.txt").write_text(JOB, encoding="utf-8")
    write_docx(tmp_path / "resume.docx", DECLARATION + document(RESUME_BODY))
    write_docx(tmp_path / "job.docx", DECLARATION + document(f"<w:p><w:r><w:t>{JOB}</w:t></w:r></w:p>"))
    upper = tmp_path / "upper" / "resume.DOCX"  # own folder: Windows file names ignore case
    upper.parent.mkdir()
    upper.write_bytes((tmp_path / "resume.docx").read_bytes())

    for resume, job in (("resume.docx", "j.txt"), (str(upper), "j.txt"), ("r.txt", "job.docx")):
        result = run(tmp_path, "match", resume, job)
        assert result.returncode == 0, (resume, job, result.stderr)
        assert result.stdout == RESULT, (resume, job)


def test_tc199_unreadable_word_files(tmp_path: Path) -> None:
    """TC-199 each unreadable .docx gives exit 2, one clear message, a hint and no traceback."""
    (tmp_path / "r.txt").write_text(RESUME, encoding="utf-8")
    (tmp_path / "j.txt").write_text(JOB, encoding="utf-8")
    good_xml = document(RESUME_BODY)
    write_docx(tmp_path / "good.docx", DECLARATION + good_xml)
    good = (tmp_path / "good.docx").read_bytes()

    (tmp_path / "broken.docx").write_bytes(good[: len(good) // 2])
    (tmp_path / "text.docx").write_text(RESUME, encoding="utf-8")
    write_docx(tmp_path / "nopart.docx", DECLARATION + good_xml, part="word/other.xml")
    write_docx(tmp_path / "badxml.docx", DECLARATION + good_xml.removesuffix("</w:document>"))
    write_docx(tmp_path / "doctype.docx", DECLARATION + "<!DOCTYPE w:document>" + good_xml)
    (tmp_path / "empty.docx").write_bytes(b"")
    filler = "<w:p><w:r><w:t>" + "a" * (11 * 1024 * 1024) + "</w:t></w:r></w:p>"
    write_docx(tmp_path / "big.docx", DECLARATION + document(RESUME_BODY + filler))

    names = ("broken", "text", "nopart", "badxml", "doctype", "empty", "big")
    cases = [(f"{name}.docx", "j.txt", f"{name}.docx") for name in names]
    cases.append(("r.txt", "broken.docx", "broken.docx"))
    for resume, job, bad in cases:
        result = run(tmp_path, "match", resume, job)
        context = (resume, job, result.stderr)
        assert result.returncode == 2, context
        assert result.stdout == "", context
        lines = result.stderr.splitlines()
        assert any(line == f"cannot read as Word: {bad}" for line in lines), context
        # ".txt" in the hint is an extra check from the use case text.
        assert any(line.startswith("hint: ") and ".txt" in line for line in lines), context
        assert "Traceback" not in result.stderr, context
