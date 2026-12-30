"""UAT for UC-20 career match --paste: the real CLI as a subprocess, with the texts piped as bytes."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RESUME = b"Built Python services\n\nwith SQL\n\n\nand docker.\n"
JOB = b"\nWe need Python, SQL,\n\nDocker, Kubernetes\n\n\nand AWS.\n"
FULL = RESUME + b"END\n" + JOB + b"end \n"
RESULT = "match: 3/5 skills (60%)\nhave: Python, SQL, Docker\nmissing: Kubernetes, AWS\n"
PROMPTS = (
    "Paste your resume, then type END on its own line:",
    "Paste the job description, then type END on its own line:",
)


def run(tmp_path: Path, *args: str, stdin: bytes = b"", agent: bool = False) -> tuple[int, str, str]:
    """Run the CLI; stdin is bytes so that Windows text mode cannot change the line ends under test."""
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT", "CAREER_WORKSPACE"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1")
    if agent:
        env["CAREER_AGENT"] = "1"
    done = subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=tmp_path, env=env, input=stdin, capture_output=True, timeout=60,
    )
    out, err = (raw.decode("utf-8", "replace").replace("\r\n", "\n") for raw in (done.stdout, done.stderr))
    assert "Traceback" not in out + err, (args, err)
    return done.returncode, out, err


def test_tc203_paste_gives_the_file_result(tmp_path: Path) -> None:
    """TC-203 pasted texts with blank lines give the same three lines as files, and nothing is written."""
    runs = {
        "END and end": (FULL, False),
        "no final END": (RESUME + b"END\n" + JOB, False),
        "agent": (FULL, True),
        "Windows line ends": (FULL.replace(b"\n", b"\r\n"), False),
    }
    for name, (stdin, agent) in runs.items():
        code, out, err = run(tmp_path, "match", "--paste", stdin=stdin, agent=agent)
        assert code == 0, (name, err)
        assert out == RESULT, name
        lines = err.splitlines()
        assert all(prompt in lines for prompt in PROMPTS), (name, err)
        if agent:
            assert "hint: " not in err, err
        assert list(tmp_path.iterdir()) == [], name


def test_tc204_paste_errors_and_help(tmp_path: Path) -> None:
    """TC-204 an empty text or a mixed command is exit 2 with no result, and help names the option."""
    empty_cases = (
        (b"", "resume"),
        (RESUME + b"END\n", "job description"),
        (b"END\n" + JOB, "resume"),
    )
    for stdin, missing in empty_cases:
        code, out, err = run(tmp_path, "match", "--paste", stdin=stdin)
        assert code == 2, (stdin, err)
        assert out == "", stdin
        assert f"nothing was pasted: {missing}" in err.splitlines(), (stdin, err)

    (tmp_path / "r.txt").write_bytes(RESUME)
    for extra in ("r.txt", "--demo"):
        code, out, err = run(tmp_path, "match", "--paste", extra, stdin=FULL)
        assert code == 2, (extra, err)
        assert out == "", extra

    code, out, err = run(tmp_path, "match", "--help")
    assert code == 0, err
    assert "--paste" in out

    code, out, err = run(tmp_path, "match")
    assert code == 2, err
    assert out == ""
    assert "--paste" in err
