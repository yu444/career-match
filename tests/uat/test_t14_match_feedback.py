"""UAT for the UC-20 feedback link (T14): the real CLI as a subprocess, with no workspace."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RESUME = "Built Python services with SQL and docker."
JOB = "We need Python, SQL, Docker, Kubernetes and AWS."
NO_SKILLS_JOB = "We want a friendly person."
URL = "https://github.com/yu444/career-match/issues"
WARNING = "do not paste your resume"
FILES = ("match", "r.txt", "j.txt")


def run(tmp_path: Path, *args: str, agent: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1")
    if agent:
        env["CAREER_AGENT"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


@pytest.mark.parametrize(
    ("args", "job", "first_line"),
    [
        (FILES, JOB, "match: 3/5 skills (60%)"),
        (FILES, NO_SKILLS_JOB, "match: no listed skills found in the job description"),
        (("match", "--demo"), JOB, "match: 4/7 skills (57%)"),
    ],
    ids=["normal", "no-skills", "demo"],
)
def test_tc200_feedback_link(tmp_path: Path, args: tuple[str, ...], job: str, first_line: str) -> None:
    """TC-200 each result gives a human one feedback hint; an agent gets none and the same stdout."""
    (tmp_path / "r.txt").write_text(RESUME, encoding="utf-8")
    (tmp_path / "j.txt").write_text(job, encoding="utf-8")

    human = run(tmp_path, *args)
    assert human.returncode == 0, human.stderr
    assert human.stdout.splitlines()[0] == first_line
    links = [
        line for line in human.stderr.splitlines()
        if line.startswith("hint: ") and URL in line and WARNING in line
    ]
    assert len(links) == 1, human.stderr
    assert human.stderr.count(URL) == 1

    agent = run(tmp_path, *args, agent=True)
    assert agent.returncode == 0, agent.stderr
    assert URL not in agent.stderr
    assert WARNING not in agent.stderr
    assert agent.stdout == human.stdout
