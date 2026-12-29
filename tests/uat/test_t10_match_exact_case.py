"""UAT for UC-20 exact-case skill words: the real CLI as a subprocess, with no workspace."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_WORKSPACE=str(tmp_path / "ws"))
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


def files(tmp_path: Path, resume: str, job: str) -> None:
    (tmp_path / "r.txt").write_bytes(resume.encode("utf-8"))
    (tmp_path / "j.txt").write_bytes(job.encode("utf-8"))


def test_tc190_capitalised_words_are_skills(tmp_path: Path) -> None:
    """TC-190 React, Swift, Bash and Excel with a capital are found and shown by display name."""
    files(tmp_path, "React, Bash, Excel", "We use React, Swift, Bash and Excel.")
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "match: 3/4 skills (75%)\nhave: React.js, Shell scripting, Microsoft Excel\nmissing: Swift\n"
    )


def test_tc191_ordinary_english_is_not_a_skill(tmp_path: Path) -> None:
    """TC-191 the same words as ordinary English, and Excel before at, are not counted."""
    job = "You react fast, excel in teams, Excel at sales, swift and bash through work. Python."
    files(tmp_path, "Python", job)
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "match: 1/1 skills (100%)\nhave: Python\nmissing: none\n"
