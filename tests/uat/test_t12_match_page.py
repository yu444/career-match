"""UAT for UC-21 match page: the page's core script in node against the real CLI, and the page's content."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "career" / "web" / "match.html"
RESUME = "Built Python services with SQL and docker."
# (source case number, resume, job, expected output lines)
PAIRS = [
    ("183", RESUME, "We need Python, SQL, Docker, Kubernetes and AWS.",
     ["match: 3/5 skills (60%)", "have: Python, SQL, Docker", "missing: Kubernetes, AWS"]),
    ("184", "Kubernetes, JavaScript, AWS", "k8s, JS, Amazon Web Services, kubernetes",
     ["match: 3/3 skills (100%)", "have: Kubernetes, JavaScript, AWS", "missing: none"]),
    ("185", "Java and C", "JavaScript, Node.js and C++",
     ["match: 0/3 skills (0%)", "have: none", "missing: JavaScript, Node.js, C++"]),
    ("186", RESUME, "We want a friendly person.",
     ["match: no listed skills found in the job description"]),
    ("190", "React, Bash, Excel", "We use React, Swift, Bash and Excel.",
     ["match: 3/4 skills (75%)", "have: React.js, Shell scripting, Microsoft Excel", "missing: Swift"]),
    ("191", "Python", "You react fast, excel in teams, Excel at sales, swift and bash through work. Python.",
     ["match: 1/1 skills (100%)", "have: Python", "missing: none"]),
    ("demo", (ROOT / "career" / "demo_resume.txt").read_text(encoding="utf-8"),
     (ROOT / "career" / "demo_job.txt").read_text(encoding="utf-8"),
     ["match: 4/7 skills (57%)", "have: Python, SQL, Docker, Git", "missing: Kubernetes, AWS, React.js"]),
]
FORBIDDEN = (
    "http:", "https:", "src=", "href=", "fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon",
    "localStorage", "sessionStorage", "document.cookie", "innerHTML",
)
# UC-21 Feedback link: the only link the page may hold, excepted once from the scan.
FEEDBACK_LINK = '<a href="https://github.com/yu444/career-match/issues">'
NOTES = (
    "This counts only skill words from a fixed list. It does not measure how well you fit the job.",
    "Add a missing skill to your resume only if you really have it.",
)
EMPTY_MESSAGE = "Paste both your resume and the job description."


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1")
    return env


def cli_lines(tmp_path: Path, resume: str, job: str) -> list[str]:
    (tmp_path / "r.txt").write_bytes(resume.encode("utf-8"))
    (tmp_path / "j.txt").write_bytes(job.encode("utf-8"))
    result = subprocess.run(
        [sys.executable, "-m", "career", "match", "r.txt", "j.txt"],
        cwd=tmp_path, env=clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def page_lines(tmp_path: Path, pairs: list[tuple[str, str]]) -> list[list[str]]:
    """Run matchLines of the page's core script on every pair, in one node process."""
    page = PAGE.read_text(encoding="utf-8")
    assert page.count('<script id="core">') == 1
    core = page.split('<script id="core">', 1)[1].split("</script>", 1)[0]
    call = f"process.stdout.write(JSON.stringify({json.dumps(pairs)}.map(([r, j]) => matchLines(r, j))));"
    result = subprocess.run(
        ["node", "-"], input=f"{core}\n;{call}\n",
        cwd=tmp_path, env=clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


class PageParser(HTMLParser):
    """Collect the tags of the page and the text inside labels, buttons and paragraphs."""

    def __init__(self) -> None:
        super().__init__()
        self.metas: list[dict[str, str | None]] = []
        self.textareas: list[str | None] = []
        self.texts: list[tuple[str, dict[str, str | None], str]] = []
        self._open: tuple[str, dict[str, str | None]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "meta":
            self.metas.append(values)
        elif tag == "textarea":
            self.textareas.append(values.get("id"))
        elif tag in ("label", "button", "p"):
            self._open = (tag, values)
            self.texts.append((tag, values, ""))

    def handle_data(self, data: str) -> None:
        if self._open:
            tag, values, text = self.texts[-1]
            self.texts[-1] = (tag, values, text + data)

    def handle_endtag(self, tag: str) -> None:
        if self._open and self._open[0] == tag:
            self._open = None


def test_tc194_page_gives_the_same_lines_as_the_cli(tmp_path: Path) -> None:
    """TC-194 matchLines of the page and career match give identical, expected lines for every pair."""
    shown = page_lines(tmp_path, [(resume, job) for _, resume, job, _ in PAIRS])
    for (name, resume, job, expected), lines in zip(PAIRS, shown, strict=True):
        assert cli_lines(tmp_path, resume, job) == expected, name
        assert lines == expected, name


def test_tc196_page_content_and_no_network_or_storage() -> None:
    """TC-196 the page has its viewport, labelled boxes, buttons, notes and message, and no forbidden token."""
    page = PAGE.read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(page)
    parser.close()

    viewports = [meta.get("content") or "" for meta in parser.metas if meta.get("name") == "viewport"]
    assert len(viewports) == 1
    assert "width=device-width" in viewports[0]

    assert len(parser.textareas) == 2
    assert None not in parser.textareas
    labels = {values.get("for"): text.strip() for tag, values, text in parser.texts if tag == "label"}
    assert set(labels) == set(parser.textareas)
    assert all(labels.values())

    assert [text.strip() for tag, _, text in parser.texts if tag == "button"] == ["Compare", "Try a sample"]
    paragraphs = [text.strip() for tag, _, text in parser.texts if tag == "p"]
    for note in NOTES:
        assert note in paragraphs
    assert EMPTY_MESSAGE in page

    scanned = page.replace(FEEDBACK_LINK, "", 1)
    assert [token for token in FORBIDDEN if token in scanned] == []
