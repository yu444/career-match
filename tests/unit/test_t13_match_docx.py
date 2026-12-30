"""Unit tests for UC-20 Word (.docx) files (T13, TC-198, TC-199)."""

from __future__ import annotations

import io
import random
import zipfile
from pathlib import Path

import pytest

from career import UsageError, hints, match
from career.__main__ import main

NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

RESUME_BODY = (
    '<w:p><w:r><w:t>Built Py</w:t></w:r>'
    '<w:r><w:t xml:space="preserve">thon services with </w:t></w:r></w:p>'
    "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>SQL</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    "<w:p><w:r><w:t>and</w:t><w:tab/><w:t>docker.</w:t></w:r></w:p>"
)
RESUME_TEXT = "Built Python services with SQL and docker."
RESUME_WORDS = ["Built", "Python", "services", "with", "SQL", "and", "docker."]
JOB_TEXT = "We need Python, SQL, Docker, Kubernetes and AWS."
JOB_BODY = f"<w:p><w:r><w:t>{JOB_TEXT}</w:t></w:r></w:p>"
EXPECTED = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run each test without the developer's agent or workspace variables."""
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    monkeypatch.delenv("CAREER_WORKSPACE", raising=False)


def _run(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def _write_bytes(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    return str(path)


def _wrap(body: str, ns: str = NS, encoding: str = "UTF-8") -> str:
    return (
        f'<?xml version="1.0" encoding="{encoding}"?>'
        f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
    )


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buf.getvalue()


def _docx_bytes(body: str, ns: str = NS) -> bytes:
    return _zip_bytes({"word/document.xml": _wrap(body, ns).encode("utf-8")})


GOOD = _docx_bytes(RESUME_BODY)
JOB_DOC = _docx_bytes(JOB_BODY)


def _words(tmp_path: Path, body: str, ns: str = NS) -> list[str]:
    path = _write_bytes(tmp_path / "r.docx", _docx_bytes(body, ns))
    return match.read_text(path).split()


@pytest.mark.parametrize("name", ["r.docx", "r.DOCX", "r.Docx"])
def test_docx_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str) -> None:
    """A Word resume is read in any extension case against a text job."""
    resume = _write_bytes(tmp_path / name, GOOD)
    job = _write(tmp_path / "j.txt", JOB_TEXT)
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out == EXPECTED


def test_docx_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A Word job file is read against a text resume."""
    resume = _write(tmp_path / "r.txt", RESUME_TEXT)
    job = _write_bytes(tmp_path / "j.docx", JOB_DOC)
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out == EXPECTED


def test_both_docx(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Both the resume and the job can be Word files."""
    resume = _write_bytes(tmp_path / "r.docx", GOOD)
    job = _write_bytes(tmp_path / "j.docx", JOB_DOC)
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out == EXPECTED


def test_runs_join(tmp_path: Path) -> None:
    """Text split over two runs joins with nothing between them."""
    words = _words(tmp_path, "<w:p><w:r><w:t>Py</w:t></w:r><w:r><w:t>thon</w:t></w:r></w:p>")
    assert words == ["Python"]


def test_paragraphs_and_cells_split(tmp_path: Path) -> None:
    """Paragraphs and table cells are separated by whitespace."""
    body = (
        "<w:p><w:r><w:t>Java</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Script</w:t></w:r></w:p>"
        "<w:tbl><w:tr>"
        "<w:tc><w:p><w:r><w:t>SQL</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Docker</w:t></w:r></w:p></w:tc>"
        "</w:tr></w:tbl>"
    )
    assert _words(tmp_path, body) == ["Java", "Script", "SQL", "Docker"]


@pytest.mark.parametrize("element", ["tab", "ptab", "br", "cr"])
def test_break_elements_are_whitespace(tmp_path: Path, element: str) -> None:
    """Tab and line-break elements separate words."""
    body = f"<w:p><w:r><w:t>a</w:t><w:{element}/><w:t>b</w:t></w:r></w:p>"
    assert _words(tmp_path, body) == ["a", "b"]


def test_no_break_hyphen(tmp_path: Path) -> None:
    """A no-break hyphen joins the words around it."""
    body = "<w:p><w:r><w:t>a</w:t><w:noBreakHyphen/><w:t>b</w:t></w:r></w:p>"
    assert _words(tmp_path, body) == ["a-b"]


def test_text_box_does_not_glue(tmp_path: Path) -> None:
    """A text box inside a paragraph gets its own whitespace boundary."""
    body = (
        "<w:p><w:r><w:t>Python</w:t></w:r>"
        "<w:r><w:pict><w:txbxContent><w:p><w:r><w:t>SQL</w:t></w:r></w:p></w:txbxContent></w:pict></w:r>"
        "<w:r><w:t>Docker</w:t></w:r></w:p>"
    )
    assert _words(tmp_path, body) == ["Python", "SQL", "Docker"]


def test_hidden_text_is_not_read(tmp_path: Path) -> None:
    """Deleted tracked text and field codes are not read."""
    body = (
        "<w:p><w:del><w:r><w:delText>Java</w:delText></w:r></w:del>"
        "<w:r><w:instrText>Kotlin</w:instrText></w:r>"
        "<w:r><w:t>Python</w:t></w:r></w:p>"
    )
    assert _words(tmp_path, body) == ["Python"]


def test_escaped_and_non_ascii_text(tmp_path: Path) -> None:
    """XML entities are decoded and non-ASCII text is kept."""
    assert _words(tmp_path, "<w:p><w:r><w:t>C&amp;D é</w:t></w:r></w:p>") == ["C&D", "é"]


def test_other_namespace(tmp_path: Path) -> None:
    """Elements in another namespace (Strict Word) are read the same way."""
    other = _write_bytes(tmp_path / "other.docx", _docx_bytes(RESUME_BODY, ns="urn:x"))
    assert match.read_text(other).split() == RESUME_WORDS


def test_utf16_document(tmp_path: Path) -> None:
    """A document encoded and declared as UTF-16 is read."""
    xml = _wrap(RESUME_BODY, encoding="UTF-16").encode("utf-16")
    path = _write_bytes(tmp_path / "r.docx", _zip_bytes({"word/document.xml": xml}))
    assert match.read_text(path).split() == RESUME_WORDS


def test_empty_document(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A valid document with no paragraph reads as empty text."""
    resume = _write_bytes(tmp_path / "r.docx", _docx_bytes(""))
    job = _write(tmp_path / "j.txt", "Python")
    code, out, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert out.splitlines()[0] == "match: 0/1 skills (0%)"


def _bad_bytes(kind: str) -> bytes:
    good = GOOD
    if kind == "half":
        return good[: len(good) // 2]
    if kind == "text":
        return b"This is plain text, not a Word file."
    if kind == "empty":
        return b""
    if kind == "password":
        return bytes.fromhex("d0cf11e0a1b11ae1") + bytes(504)
    if kind == "encrypted":
        data = bytearray(good)
        central = data.find(b"PK\x01\x02")
        data[6] |= 1
        data[central + 8] |= 1
        return bytes(data)
    if kind == "nopart":
        return _zip_bytes({"other.xml": b"<x/>"})
    if kind == "badxml":
        return _zip_bytes({"word/document.xml": b"<w:document>"})
    if kind == "emptypart":
        return _zip_bytes({"word/document.xml": b""})
    if kind == "badenc":
        return _zip_bytes({"word/document.xml": b'<?xml version="1.0" encoding="nope"?><a/>'})
    if kind == "doctype":
        return _zip_bytes({"word/document.xml": b"<!DOCTYPE a><a/>"})
    if kind == "doctype_utf16":
        xml = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a><a/>'.encode("utf-16")
        return _zip_bytes({"word/document.xml": xml})
    if kind == "doctype_entities":
        smiles = '<!DOCTYPE a [<!ENTITY e0 "lol">' + "".join(
            f'<!ENTITY e{i} "{f"&e{i - 1};" * 10}">' for i in range(1, 10)
        ) + "]><a>&e9;</a>"
        return _zip_bytes({"word/document.xml": smiles.encode("utf-8")})
    if kind == "toobig":
        return _docx_bytes("<w:p><w:r><w:t>" + "a" * match.DOCX_LIMIT + "</w:t></w:r></w:p>")
    raise AssertionError(kind)


@pytest.mark.parametrize("which", ["resume", "job"])
@pytest.mark.parametrize(
    "kind",
    [
        "half",
        "text",
        "empty",
        "password",
        "encrypted",
        "nopart",
        "badxml",
        "emptypart",
        "badenc",
        "doctype",
        "doctype_utf16",
        "doctype_entities",
        "toobig",
    ],
)
def test_bad_docx(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    which: str,
    kind: str,
) -> None:
    """Every unreadable Word file fails on both arguments with one line, a hint and no traceback."""
    bad = _write_bytes(tmp_path / "bad.docx", _bad_bytes(kind))
    good = _write(tmp_path / "good.txt", RESUME_TEXT)
    argv = ["match", bad, good] if which == "resume" else ["match", good, bad]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    lines = err.splitlines()
    assert lines[0] == f"cannot read as Word: {bad}"
    assert len(lines) == 2
    assert lines[1].startswith("hint: ")
    assert "open the file in Word" in lines[1]
    assert ".txt" in lines[1]
    assert "Traceback" not in err


def test_random_damage_never_tracebacks(tmp_path: Path) -> None:
    """Randomly damaged copies either read or raise UsageError, never another exception."""
    path = tmp_path / "f.docx"
    rng = random.Random(1)
    ok = bad = 0
    for _ in range(500):
        data = bytearray(GOOD)
        for _ in range(rng.randint(1, 3)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        path.write_bytes(bytes(data))
        try:
            result = match.read_text(str(path))
        except UsageError as exc:
            assert str(exc).startswith("cannot read as Word: ")
            bad += 1
        else:
            assert isinstance(result, str)
            ok += 1
    assert ok >= 1
    assert bad >= 1


def test_size_limit_boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exactly the size limit is accepted; one byte more is refused."""
    xml = _wrap("<w:p><w:r><w:t>Python</w:t></w:r></w:p>").encode("utf-8")
    path = _write_bytes(tmp_path / "r.docx", _zip_bytes({"word/document.xml": xml}))
    monkeypatch.setattr(match, "DOCX_LIMIT", len(xml))
    assert match.read_text(path).split() == ["Python"]
    monkeypatch.setattr(match, "DOCX_LIMIT", len(xml) - 1)
    with pytest.raises(UsageError, match=r"^cannot read as Word: "):
        match.read_text(path)


def test_size_limit_value() -> None:
    """The unpacked size limit is 10 MB."""
    assert match.DOCX_LIMIT == 10 * 1024 * 1024


def test_lying_size_header(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A zip header that claims a tiny size does not bypass the limit."""
    body = "<w:p><w:r><w:t>Python in a reasonably long sentence</w:t></w:r></w:p>"
    data = bytearray(_docx_bytes(body))
    central = data.find(b"PK\x01\x02")
    data[22:26] = (1).to_bytes(4, "little")
    data[central + 24 : central + 28] = (1).to_bytes(4, "little")
    path = _write_bytes(tmp_path / "r.docx", bytes(data))
    monkeypatch.setattr(match, "DOCX_LIMIT", 4)
    with pytest.raises(UsageError, match=r"^cannot read as Word: "):
        match.read_text(path)


@pytest.mark.parametrize("which", ["resume", "job"])
@pytest.mark.parametrize("kind", ["missing", "folder"])
def test_missing_docx_and_folder(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    which: str,
    kind: str,
) -> None:
    """A missing or folder path ending .docx is reported as text, not Word."""
    path = tmp_path / "x.docx"
    if kind == "folder":
        path.mkdir()
    good = _write(tmp_path / "good.txt", JOB_TEXT)
    argv = ["match", str(path), good] if which == "resume" else ["match", good, str(path)]
    code, out, err = _run(capsys, argv)
    assert code == 2
    assert out == ""
    assert err.splitlines()[0] == f"cannot read as text: {path}"


@pytest.mark.parametrize("name", ["r.doc", "r.txt"])
def test_docx_content_under_another_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    """Word content in a non-Word file name is refused as text."""
    path = _write_bytes(tmp_path / name, GOOD)
    job = _write(tmp_path / "j.txt", JOB_TEXT)
    code, out, err = _run(capsys, ["match", path, job])
    assert code == 2
    assert out == ""
    assert err.splitlines()[0] == f"cannot read as text: {path}"


def test_text_hint_names_both_formats(capsys: pytest.CaptureFixture[str]) -> None:
    """The unreadable-text hint names plain text, Word and PDF."""
    hints.usage_hint("cannot read as text: x")
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("hint: ")
    assert ".txt" in lines[0]
    assert "(.docx)" in lines[0]
    assert "PDF" in lines[0]


def test_word_hint_wins_over_row_hint(capsys: pytest.CaptureFixture[str]) -> None:
    """The Word hint comes first and is the only hint for that message."""
    hints.usage_hint("cannot read as Word: J-1 is NEW; approve needs SCORED")
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("hint: ")
    assert "J-1" not in lines[0]


def test_agent_gets_no_hint_for_bad_docx(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CAREER_AGENT=1 leaves only the error line, with no hint."""
    bad = _write(tmp_path / "r.docx", "plain text, not a zip")
    job = _write(tmp_path / "j.txt", "Python")
    monkeypatch.setenv("CAREER_AGENT", "1")
    code, out, err = _run(capsys, ["match", bad, job])
    assert code == 2
    assert out == ""
    assert err == f"cannot read as Word: {bad}\n"


def test_both_bad_reports_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """When both files are bad, only the resume path is reported."""
    resume = _write(tmp_path / "resume.docx", "not a zip")
    job = _write(tmp_path / "job.docx", "not a zip either")
    code, out, err = _run(capsys, ["match", resume, job])
    assert code == 2
    assert out == ""
    assert resume in err
    assert job not in err


def test_docx_text_is_never_printed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Resume words never reach stdout or stderr, for a good or a broken document."""
    job = _write(tmp_path / "j.txt", "Python")
    good = _write_bytes(tmp_path / "good.docx", _docx_bytes("<w:p><w:r><w:t>Jane zz-secret Python</w:t></w:r></w:p>"))
    code, out, err = _run(capsys, ["match", good, job])
    assert code == 0
    assert "Jane" not in out and "zz-secret" not in out
    assert "Jane" not in err and "zz-secret" not in err
    broken_xml = (
        f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{NS}"><w:body>'
        "<w:p><w:r><w:t>Jane zz-secret Python</w:t></w:r>"
    ).encode("utf-8")
    broken = _write_bytes(tmp_path / "broken.docx", _zip_bytes({"word/document.xml": broken_xml}))
    code, out, err = _run(capsys, ["match", broken, job])
    assert code == 2
    assert "Jane" not in out and "zz-secret" not in out
    assert "Jane" not in err and "zz-secret" not in err


def test_docx_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A good and a bad Word run leave every file in the folder unchanged."""

    def snapshot() -> dict[str, bytes | str]:
        return {
            path.name: path.read_bytes() if path.is_file() else "<dir>"
            for path in sorted(tmp_path.iterdir())
        }

    resume = _write_bytes(tmp_path / "r.docx", GOOD)
    job = _write(tmp_path / "j.txt", JOB_TEXT)
    before = snapshot()
    code, _, _ = _run(capsys, ["match", resume, job])
    assert code == 0
    assert snapshot() == before
    bad = _write(tmp_path / "bad.docx", "plain text")
    before = snapshot()
    code, _, _ = _run(capsys, ["match", bad, job])
    assert code == 2
    assert snapshot() == before


def test_help_names_word(capsys: pytest.CaptureFixture[str]) -> None:
    """The help of match names Word for both the resume and the job."""
    with pytest.raises(SystemExit) as exc:
        main(["match", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert out.count("(.docx)") == 2
