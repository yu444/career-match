"""UAT for UC-20 career match --demo: the real CLI as a subprocess, with no workspace."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RESULT = "match: 4/7 skills (57%)\nhave: Python, SQL, Docker, Git\nmissing: Kubernetes, AWS, React.js\n"
OWN_FILES = "career match <resume> <job>"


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


def snapshot(folder: Path) -> dict[str, tuple[int, bytes | None]]:
    """Map each path below ``folder`` to its modification time and bytes (None for a folder)."""
    return {
        str(path.relative_to(folder)): (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
        for path in folder.rglob("*")
    }


def test_tc192_demo_shows_a_sample_result(tmp_path: Path) -> None:
    """TC-192 the demo prints the sample result, says it is sample data and writes nothing."""
    human = run(tmp_path, "match", "--demo")
    assert human.returncode == 0, human.stderr
    assert human.stdout == RESULT
    hints = [line for line in human.stderr.splitlines() if line.startswith("hint: ")]
    assert any("sample data" in line for line in hints), human.stderr
    assert any(OWN_FILES in line for line in hints), human.stderr
    assert snapshot(tmp_path) == {}

    agent = run(tmp_path, "match", "--demo", agent=True)
    assert agent.returncode == 0, agent.stderr
    assert agent.stdout == RESULT
    assert "hint: " not in agent.stderr
    assert snapshot(tmp_path) == {}

    shown = run(tmp_path, "--help")
    assert shown.returncode == 0, shown.stderr
    assert "career match --demo" in shown.stdout


def test_tc193_wrong_arguments_say_what_to_give(tmp_path: Path) -> None:
    """TC-193 the demo with a file, or match without both files, is a usage error."""
    (tmp_path / "r.txt").write_bytes(b"Python")
    (tmp_path / "j.txt").write_bytes(b"Python and SQL")
    before = snapshot(tmp_path)
    for args in (("--demo", "r.txt"), (), ("r.txt",)):
        result = run(tmp_path, "match", *args)
        assert result.returncode == 2, (args, result.stderr)
        assert result.stdout == "", args
        assert OWN_FILES in result.stderr, (args, result.stderr)
    assert snapshot(tmp_path) == before
