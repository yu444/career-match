"""Repository gates for T01 (TC-156, TC-157)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ruff_clean() -> None:
    """TC-156 ruff check passes on the whole repository."""
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "."],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_workspace_ignored() -> None:
    """TC-157 workspace/ is ignored by git."""
    result = subprocess.run(
        ["git", "check-ignore", "workspace/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "workspace/"
