"""UAT for the UC-21 headline and skill groups: the page's core script in node, the real CLI, and the page's text."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import test_t12_match_page as t12

RESUME = "Python and Docker"
FIRST_JOB = "\n".join([
    "Requirements:", "- Python", "- Kubernetes", "", "Nice to have:", "- Docker", "- AWS", "", "Responsibilities:", "- SQL",
])
# (job, expected groups)
CASES = [
    (FIRST_JOB, {"must": {"have": ["Python"], "missing": ["Kubernetes", "SQL"]},
                 "nice": {"have": ["Docker"], "missing": ["AWS"]}}),
    ("We need Python.\nAWS is a plus.", {"must": {"have": ["Python"], "missing": []},
                                         "nice": {"have": [], "missing": ["AWS"]}}),
    ("Must know Python.\nPython preferred, Git preferred.", {"must": {"have": ["Python"], "missing": []},
                                                             "nice": {"have": [], "missing": ["Git"]}}),
]


def page_groups(tmp_path: Path, pairs: list[tuple[str, str]]) -> list[dict]:
    """Run groups of the page's core script on every pair, in one node process."""
    core = t12.PAGE.read_text(encoding="utf-8").split('<script id="core">', 1)[1].split("</script>", 1)[0]
    call = f"process.stdout.write(JSON.stringify({json.dumps(pairs)}.map(([r, j]) => groups(r, j))));"
    result = subprocess.run(
        ["node", "-"], input=f"{core}\n;{call}\n",
        cwd=tmp_path, env=t12.clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_tc212_groups_and_same_lines_as_the_cli(tmp_path: Path) -> None:
    """TC-212 groups splits must-have from nice-to-have skills, and matchLines still equals the CLI."""
    pairs = [(RESUME, job) for job, _ in CASES]
    assert page_groups(tmp_path, pairs) == [expected for _, expected in CASES]
    shown = t12.page_lines(tmp_path, pairs)
    assert shown == [t12.cli_lines(tmp_path, resume, job) for resume, job in pairs]
    assert shown[0][0] == "match: 2/5 skills (40%)"


def test_tc213_page_holds_the_headline_and_section_texts() -> None:
    """TC-213 the page holds the new count line and both section headings, and every earlier page check holds."""
    page = t12.PAGE.read_text(encoding="utf-8")
    for text in ("skill words matched. This is not a fit score.", "Must-have skills", "Nice-to-have skills"):
        assert text in page
    t12.test_tc196_page_content_and_no_network_or_storage()
