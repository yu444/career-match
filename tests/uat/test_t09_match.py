"""UAT for UC-20 career match: the real CLI as a subprocess, with no workspace."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RESUME = "Built Python services with SQL and docker."
JOB = "We need Python, SQL, Docker, Kubernetes and AWS."
RESULT = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"


def run(tmp_path: Path, *args: str, agent: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(
        FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07", CAREER_WORKSPACE=str(tmp_path / "ws"),
    )
    if agent:
        env["CAREER_AGENT"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )


def files(tmp_path: Path, resume: str, job: str) -> None:
    (tmp_path / "r.txt").write_bytes(resume.encode("utf-8"))
    (tmp_path / "j.txt").write_bytes(job.encode("utf-8"))


def snapshot(folder: Path) -> dict[str, tuple[int, bytes | None]]:
    """Map each path below ``folder`` to its modification time and bytes (None for a folder)."""
    return {
        str(path.relative_to(folder)): (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
        for path in folder.rglob("*")
    }


def test_tc183_counts_have_and_missing(tmp_path: Path) -> None:
    """TC-183 the three output lines name the job's skills the resume has and misses."""
    files(tmp_path, RESUME, JOB)
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == RESULT


def test_tc184_aliases_count_once(tmp_path: Path) -> None:
    """TC-184 aliases match their skill, and each skill counts once."""
    files(tmp_path, "Kubernetes, JavaScript, AWS", "k8s, JS, Amazon Web Services, kubernetes")
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "match: 3/3 skills (100%)\nhave: Kubernetes, JavaScript, AWS\nmissing: none\n"


def test_tc185_no_match_inside_longer_names(tmp_path: Path) -> None:
    """TC-185 Java is not found in JavaScript, nor JS in Node.js, nor C++ in C."""
    files(tmp_path, "Java and C", "JavaScript, Node.js and C++")
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "match: 0/3 skills (0%)\nhave: none\nmissing: JavaScript, Node.js, C++\n"


def test_tc186_job_without_listed_skills(tmp_path: Path) -> None:
    """TC-186 a job that names no listed skill gives one line and exit 0."""
    files(tmp_path, RESUME, "We want a friendly person.")
    result = run(tmp_path, "match", "r.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "match: no listed skills found in the job description\n"


def test_tc187_unreadable_files(tmp_path: Path) -> None:
    """TC-187 each file that is not plain text gives exit 2 and a .txt hint; a BOM is accepted."""
    files(tmp_path, RESUME, JOB)
    (tmp_path / "folder").mkdir()
    (tmp_path / "nul.txt").write_bytes(b"Python\x00")
    (tmp_path / "bytes.txt").write_bytes(bytes.fromhex("fffe41"))
    cases = (
        ("missing-resume", "j.txt", "missing-resume"),
        ("folder", "j.txt", "folder"),
        ("nul.txt", "j.txt", "nul.txt"),
        ("bytes.txt", "j.txt", "bytes.txt"),
        ("r.txt", "missing-job", "missing-job"),
    )
    for resume, job, bad in cases:
        result = run(tmp_path, "match", resume, job)
        assert result.returncode == 2, (bad, result.stderr)
        assert result.stdout == "", bad
        lines = result.stderr.splitlines()
        assert lines[0] == f"cannot read as text: {bad}"
        assert any(line.startswith("hint: ") and ".txt" in line for line in lines[1:]), (bad, result.stderr)

    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfPython")
    result = run(tmp_path, "match", "bom.txt", "j.txt")
    assert result.returncode == 0, result.stderr
    assert "have: Python" in result.stdout.splitlines()


def test_tc188_writes_nothing_and_hints(tmp_path: Path) -> None:
    """TC-188 no file is created or changed; hints go only to a human; the bare command shows match."""
    files(tmp_path, RESUME, JOB)
    before = snapshot(tmp_path)

    human = run(tmp_path, "match", "r.txt", "j.txt")
    assert human.returncode == 0, human.stderr
    assert human.stdout == RESULT
    assert any(line.startswith("hint: ") and "career init" in line for line in human.stderr.splitlines())
    assert snapshot(tmp_path) == before

    agent = run(tmp_path, "match", "r.txt", "j.txt", agent=True)
    assert agent.returncode == 0, agent.stderr
    assert agent.stdout == human.stdout
    assert "hint: " not in agent.stderr
    assert snapshot(tmp_path) == before

    bare = run(tmp_path)
    assert bare.returncode == 2
    assert "career match" in bare.stderr
    assert snapshot(tmp_path) == before
