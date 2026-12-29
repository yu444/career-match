"""Scaffold e2e test: the installed CLI starts as a process outside the repo."""

from __future__ import annotations

import os
import subprocess
import sys
import urllib.request


def _clean_env(fixture_base: str) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["FORCE_COLOR"] = "0"
    env["NO_COLOR"] = "1"
    env["CAREER_FETCH_BASE"] = fixture_base
    return env


def test_app_starts_outside_repo(tmp_path, fixture_server: str) -> None:
    gate_port = os.environ.get("PORT")
    if gate_port:
        assert fixture_server.endswith(f":{gate_port}")

    with urllib.request.urlopen(fixture_server + "/", timeout=10) as response:
        assert response.read() == b"career-fixture-ok"

    proc = subprocess.run(
        [sys.executable, "-m", "career", "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=_clean_env(fixture_server),
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "usage: career" in proc.stdout
