"""Unit tests for the match page (UC-21, T12)."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from career import match
from career.__main__ import main

PAGE = Path(match.__file__).with_name("web") / "match.html"
ROOT = Path(__file__).resolve().parents[2]
NO_SKILLS_LINE = "match: no listed skills found in the job description"
DEFAULT_RESUME = "Python, React, Excel and Machine learning"
JOBS = [
    "Python3",
    "3Python",
    "Python+",
    "+Python",
    "Python#",
    "#Python",
    ".Python",
    "Python.",
    "Python.x",
    "Python.3",
    "_Python_",
    "(Python)",
    "Python/SQL",
    "\u00e9Python",
    "Python\u4e2d",
    "C++",
    "C",
    "C#.",
    "ASP.NET and .NET",
    "Machine  learning",
    "Machine\tlearning",
    "Machine\r\nlearning",
    "Machine\u00a0learning",
    "Machine\x1clearning",
    "Machine\x85learning",
    "Machine\u3000learning",
    "Machine\ufefflearning",
    "\ufeffPython",
    "react",
    "REACT",
    "React",
    "React Native",
    "swift",
    "Swift",
    "bash",
    "Bash",
    "excel",
    "Microsoft excel",
    "Excel in",
    "Excel at",
    "Excel IN",
    "Excel  At",
    "Excel\nin",
    "Excel inside",
    "Excel in_x",
    "Excel, in",
    "Excel in teams and Excel",
    "L\u0130NUX",
    "l\u0131nux",
    "\u212aafka",
    "Kubernete\u017f",
    "k8s, JS, Amazon Web Services, kubernetes",
    "SQL Server and SQL",
    "\U0001f600 Docker then Python",
]
FORBIDDEN_TOKENS = [
    "http:",
    "https:",
    "src=",
    "href=",
    "fetch(",
    "XMLHttpRequest",
    "WebSocket",
    "sendBeacon",
    "localStorage",
    "sessionStorage",
    "document.cookie",
    "innerHTML",
]
# UC-21 Feedback link: the only link the page may hold, excepted once from the scan below.
FEEDBACK_LINK = '<a href="https://github.com/yu444/career-match/issues">'


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run each test without the developer's agent or workspace variables."""
    monkeypatch.delenv("CAREER_AGENT", raising=False)
    monkeypatch.delenv("CAREER_WORKSPACE", raising=False)


def _page_text() -> str:
    return PAGE.read_text(encoding="utf-8")


def core() -> str:
    """Return the text of the single core script."""
    text = _page_text()
    marker = '<script id="core">'
    assert text.count(marker) == 1
    start = text.index(marker) + len(marker)
    end = text.index("</script>", start)
    return text[start:end]


def node(source: str) -> object:
    """Run JavaScript on node's stdin and return its JSON output."""
    result = subprocess.run(
        ["node", "-"],
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture
def cli_lines(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Run career match on two texts and return its stdout lines."""

    def run(resume: str, job: str) -> list[str]:
        r = tmp_path / "resume.txt"
        j = tmp_path / "job.txt"
        r.write_bytes(resume.encode("utf-8"))
        j.write_bytes(job.encode("utf-8"))
        code = main(["match", str(r), str(j)])
        out = capsys.readouterr().out
        assert code == 0
        return out.splitlines()

    return run


def _demo_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").removesuffix("\n")


def test_page_skills_equal_the_list() -> None:
    """TC-195 The page's SKILLS array equals match.load_skills() in order."""
    js = "process.stdout.write(JSON.stringify(SKILLS));"
    assert node(core() + "\n" + js) == match.load_skills()


def test_page_samples_equal_the_demo_files() -> None:
    """TC-195 The page's sample texts equal the demo files without the final newline."""
    js = "process.stdout.write(JSON.stringify([SAMPLE_RESUME, SAMPLE_JOB]));"
    assert node(core() + "\n" + js) == [
        _demo_text(match.DEMO_RESUME),
        _demo_text(match.DEMO_JOB),
    ]


def test_page_is_packaged() -> None:
    """TC-195 The page is listed in package data and exists as a non-empty file."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    data = pyproject["tool"]["setuptools"]["package-data"]["career"]
    for name in ("demo_resume.txt", "demo_job.txt", "skills.txt", "slop_words.txt", "web/match.html"):
        assert name in data
    assert PAGE.is_file()
    assert PAGE.stat().st_size > 0


def test_core_uses_no_page_object() -> None:
    """The core script uses neither document nor window."""
    text = core()
    assert "document" not in text
    assert "window" not in text


def test_page_equals_the_cli(cli_lines) -> None:
    """The page's matchLines equals career match for every boundary and case pair."""
    pairs = [[DEFAULT_RESUME, job] for job in JOBS]
    js = (
        f"const PAIRS = {json.dumps(pairs)};\n"
        "process.stdout.write(JSON.stringify(PAIRS.map(([r, j]) => matchLines(r, j))));"
    )
    results = node(core() + "\n" + js)
    for job, result in zip(JOBS, results, strict=True):
        assert result == cli_lines(DEFAULT_RESUME, job), job


def test_each_field_is_found() -> None:
    """Every matchable field of every skill is found as on the CLI; unchanged spelling names the skill."""
    skills = match.load_skills()
    cases: list[tuple[str, str, bool]] = []
    for names in skills:
        display = names[0].lstrip("=~")
        for field in names:
            if field.startswith("~"):
                continue
            base = field.lstrip("=")
            for text in (base, base.lower(), base.upper()):
                cases.append((text, display, text == base))
    texts = json.dumps([text for text, _, _ in cases])
    js = (
        f"const TEXTS = {texts};\n"
        "process.stdout.write(JSON.stringify(TEXTS.map((t) => find(t))));"
    )
    results = node(core() + "\n" + js)
    for (text, display, unchanged), result in zip(cases, results, strict=True):
        assert result == match.find(text, skills), text
        if unchanged:
            assert display in result, text


def test_sample_result() -> None:
    """The page's sample pair gives the three sample lines."""
    js = "process.stdout.write(JSON.stringify(matchLines(SAMPLE_RESUME, SAMPLE_JOB)));"
    assert node(core() + "\n" + js) == [
        "match: 4/7 skills (57%)",
        "have: Python, SQL, Docker, Git",
        "missing: Kubernetes, AWS, React.js",
    ]


def test_no_listed_skill() -> None:
    """A job with no listed skill and an empty job each give the one no-skills line."""
    jobs = json.dumps(["We want a friendly person.", ""])
    js = (
        f"const JOBS = {jobs};\n"
        "process.stdout.write(JSON.stringify(JOBS.map((j) => matchLines(SAMPLE_RESUME, j))));"
    )
    for result in node(core() + "\n" + js):
        assert result == [NO_SKILLS_LINE]


def test_percent_rounds_down() -> None:
    """The percentage rounds down, and no matching skills gives 0% with have: none."""
    job = json.dumps("Python, SQL, Docker")
    js = (
        f"const JOB = {job};\n"
        'process.stdout.write(JSON.stringify([matchLines("Python, SQL", JOB), matchLines("Go", JOB)]));'
    )
    results = node(core() + "\n" + js)
    assert results[0] == [
        "match: 2/3 skills (66%)",
        "have: Python, SQL",
        "missing: Docker",
    ]
    assert results[1] == [
        "match: 0/3 skills (0%)",
        "have: none",
        "missing: Python, SQL, Docker",
    ]


@pytest.mark.parametrize("token", FORBIDDEN_TOKENS)
def test_page_holds_no_network_or_storage(token: str) -> None:
    """The page holds none of the forbidden network or storage tokens."""
    assert token not in _page_text().replace(FEEDBACK_LINK, "", 1)


def test_page_blocks_network_loads() -> None:
    """The page has a Content-Security-Policy meta tag that blocks every load."""
    metas = re.findall(r"<meta\b[^>]*>", _page_text())
    tags = [tag for tag in metas if 'http-equiv="Content-Security-Policy"' in tag]
    assert len(tags) == 1
    assert "default-src 'none'" in tags[0]


def test_text_boxes_keep_text_private() -> None:
    """Both text boxes disable spellcheck and autocomplete."""
    tags = re.findall(r"<textarea\b[^>]*>", _page_text())
    assert len(tags) == 2
    for tag in tags:
        assert 'spellcheck="false"' in tag
        assert 'autocomplete="off"' in tag
