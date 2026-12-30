"""UAT for UC-20 skills beyond software: the real CLI and the page's core script on the same job posts."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "career" / "web" / "match.html"
RESUME = "Excel"
# (job post, expected output lines)
POSTS = [
    (
        "Accounts Executive: accounts payable, accounts receivable, bank reconciliation, GST filing, Xero, SAP, "
        "month-end closing, Excel.",
        [
            "match: 1/8 skills (12%)",
            "have: Microsoft Excel",
            "missing: Accounts payable, Accounts receivable, Bank reconciliation, GST, Xero, SAP, Month-end closing",
        ],
    ),
    (
        "Marketing Executive: social media, content writing, SEO, Google Analytics, Canva, email campaigns, "
        "copywriting.",
        [
            "match: 0/7 skills (0%)",
            "have: none",
            "missing: Social media, Content writing, SEO, Google Analytics, Canva, Email marketing, Copywriting",
        ],
    ),
    (
        "Admin Assistant: data entry, calendar management, Microsoft Office, minute taking, customer service.",
        [
            "match: 0/5 skills (0%)",
            "have: none",
            "missing: Data entry, Calendar management, Microsoft Office, Minute taking, Customer service",
        ],
    ),
    (
        "Tutor: lesson planning, classroom management, curriculum design, PowerPoint, parent communication.",
        [
            "match: 0/5 skills (0%)",
            "have: none",
            "missing: Lesson planning, Classroom management, Curriculum design, Microsoft PowerPoint, "
            "Parent communication",
        ],
    ),
    (
        "Staff Nurse: patient care, medication administration, wound dressing, BCLS, infection control.",
        [
            "match: 0/5 skills (0%)",
            "have: none",
            "missing: Patient care, Medication administration, Wound care, BCLS, Infection control",
        ],
    ),
]
LOWER_CASE_POST = "Do not sap our energy. Pack a canva bag, gst and xero in lower case, bcls too."
NO_SKILLS = "match: no listed skills found in the job description"


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1")
    return env


def cli_output(tmp_path: Path, job: str) -> str:
    """Run the real CLI on the resume and one job post and return its stdout."""
    (tmp_path / "r.txt").write_bytes(RESUME.encode("utf-8"))
    (tmp_path / "j.txt").write_bytes(job.encode("utf-8"))
    result = subprocess.run(
        [sys.executable, "-m", "career", "match", "r.txt", "j.txt"],
        cwd=tmp_path, env=clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def page_lines(tmp_path: Path, job: str) -> list[str]:
    """Run matchLines of the page's core script in node."""
    page = PAGE.read_text(encoding="utf-8")
    assert page.count('<script id="core">') == 1
    core = page.split('<script id="core">', 1)[1].split("</script>", 1)[0]
    call = f"process.stdout.write(JSON.stringify(matchLines({json.dumps(RESUME)}, {json.dumps(job)})));"
    result = subprocess.run(
        ["node", "-"], input=f"{core}\n;{call}\n",
        cwd=tmp_path, env=clean_env(), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_tc201_posts_beyond_software_name_their_skills(tmp_path: Path) -> None:
    """TC-201 five non-software job posts give the expected three lines on the CLI and the page."""
    for job, expected in POSTS:
        assert cli_output(tmp_path, job) == "\n".join(expected) + "\n", job
        assert page_lines(tmp_path, job) == expected, job


def test_tc202_lower_case_words_are_not_skills(tmp_path: Path) -> None:
    """TC-202 sap, canva, gst, xero and bcls in lower case find no listed skill on the CLI and the page."""
    assert cli_output(tmp_path, LOWER_CASE_POST) == NO_SKILLS + "\n"
    assert page_lines(tmp_path, LOWER_CASE_POST) == [NO_SKILLS]
