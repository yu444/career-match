"""UAT for the friendly match page (UC-21): the summary of the core script in node, and the page's fixed text."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import test_t12_match_page as t12

NO_SKILLS_LINE = "match: no listed skills found in the job description"
PAGE_TEXTS = (
    "See which skills in a job ad your resume names, and which it misses.",
    "Your text stays on this device. Nothing is uploaded or saved.",
    "You have",
    "Missing",
    "No listed skills found in the job description.",
    "@media (min-width: 800px)",
)


def names(line: str, prefix: str) -> list[str]:
    """Return the skill names of a 'have: ' or 'missing: ' line."""
    assert line.startswith(prefix), line
    rest = line.removeprefix(prefix)
    return [] if rest == "none" else rest.split(", ")


def summaries_and_lines(tmp_path: Path) -> list[dict]:
    """Run summary and matchLines of the core script on every pair, in one node process."""
    page = t12.PAGE.read_text(encoding="utf-8")
    assert page.count('<script id="core">') == 1
    core = page.split('<script id="core">', 1)[1].split("</script>", 1)[0]
    pairs = json.dumps([(resume, job) for _, resume, job, _ in t12.PAIRS])
    call = (
        f"process.stdout.write(JSON.stringify({pairs}.map(([r, j]) => "
        "({summary: summary(r, j), lines: matchLines(r, j)}))));"
    )
    result = subprocess.run(
        ["node", "-"], input=f"{core}\n;{call}\n",
        cwd=tmp_path, env=t12.clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_tc205_summary_agrees_with_the_lines(tmp_path: Path) -> None:
    """TC-205 summary has the totals, percentage, names and steps that agree with matchLines for every pair."""
    no_skills = []
    for (case, *_), got in zip(t12.PAIRS, summaries_and_lines(tmp_path), strict=True):
        summary, lines = got["summary"], got["lines"]
        assert set(summary) == {"total", "found", "pct", "have", "missing"}, case
        if lines == [NO_SKILLS_LINE]:
            no_skills.append(case)
            assert summary == {"total": 0, "found": 0, "pct": 0, "have": [], "missing": []}, case
            continue
        assert len(lines) == 3, case
        score = re.fullmatch(r"match: (\d+)/(\d+) skills \((\d+)%\)", lines[0])
        assert score, lines[0]
        assert [summary["found"], summary["total"], summary["pct"]] == [int(part) for part in score.groups()], case
        assert summary["have"] == names(lines[1], "have: "), case
        assert summary["missing"] == [
            {"name": name, "step": f"Used {name}? Add a line saying where. New to it? Try it before you list it."}
            for name in names(lines[2], "missing: ")
        ], case
    assert no_skills == ["186"]


def test_tc206_page_texts_and_older_checks() -> None:
    """TC-206 the page holds the friendly texts and the 800px query, and every older content check still holds."""
    page = t12.PAGE.read_text(encoding="utf-8")
    assert [text for text in PAGE_TEXTS if text not in page] == []
    t12.test_tc196_page_content_and_no_network_or_storage()
