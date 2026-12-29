"""UAT for T01: the real CLI run as a subprocess from a temp folder."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

FILES = (
    "01_state_and_roadmap.md",
    "02_market_research.md",
    "03_opportunities.csv",
    "04_master_evidence.md",
    "05_interview_prep.md",
    "06_feedback_log.md",
)
DIRS = ("inbox/jds", "outputs")
HEADER = (
    "id,company,title,source,url,skill_match,skill_reason,scope_alignment,scope_reason,"
    "compensation,compensation_reason,growth,growth_reason,status,updated"
)


def _env(tmp_path: Path, **extra: str | None) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PYTHONPATH", "CAREER_AGENT"):
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07", CAREER_WORKSPACE=str(tmp_path / "ws"))
    for key, value in extra.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run(tmp_path: Path, *args: str, cwd: Path | None = None, **env: str | None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "career", *args],
        cwd=cwd or tmp_path,
        env=_env(tmp_path, **env),
        capture_output=True,
        text=True,
        timeout=60,
    )


def lines(result: subprocess.CompletedProcess) -> list[str]:
    return result.stdout.splitlines()


def assert_initialised(ws: Path) -> None:
    for name in FILES:
        assert (ws / name).is_file(), name
    for name in DIRS:
        assert (ws / name).is_dir(), name


def snapshot(ws: Path) -> dict[str, bytes]:
    return {name: (ws / name).read_bytes() for name in FILES}


@pytest.mark.parametrize("_", [None], ids=["TC-01 init creates all items"])
def test_tc_01_init_creates_all_items(tmp_path: Path, _) -> None:
    """TC-01 init creates all items"""
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    assert_initialised(tmp_path / "ws")
    assert lines(result) == ["created inbox/jds/", "created outputs/"] + [f"created {f}" for f in FILES]


@pytest.mark.parametrize("_", [None], ids=["TC-02 init again reports exists and keeps bytes"])
def test_tc_02_init_again(tmp_path: Path, _) -> None:
    """TC-02 init again reports exists and keeps bytes"""
    assert run(tmp_path, "init").returncode == 0
    before = snapshot(tmp_path / "ws")
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    out = lines(result)
    assert len(out) == 8
    assert all(line.startswith("exists ") for line in out)
    assert snapshot(tmp_path / "ws") == before


@pytest.mark.parametrize("_", [None], ids=["TC-03 init repairs a deleted csv"])
def test_tc_03_init_repairs(tmp_path: Path, _) -> None:
    """TC-03 init repairs a deleted csv"""
    assert run(tmp_path, "init").returncode == 0
    csv = tmp_path / "ws" / "03_opportunities.csv"
    csv.unlink()
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    out = lines(result)
    assert len(out) == 8
    assert "created 03_opportunities.csv" in out
    assert [line for line in out if line != "created 03_opportunities.csv"] == [
        line for line in out if line.startswith("exists ")
    ]
    assert sum(line.startswith("exists ") for line in out) == 7
    assert csv.is_file()


@pytest.mark.parametrize("_", [None], ids=["TC-04 csv header is the fixed column list"])
def test_tc_04_csv_header(tmp_path: Path, _) -> None:
    """TC-04 csv header is the fixed column list"""
    assert run(tmp_path, "init").returncode == 0
    text = (tmp_path / "ws" / "03_opportunities.csv").read_bytes().decode("utf-8")
    assert text.split("\n")[0] == HEADER


@pytest.mark.parametrize("_", [None], ids=["TC-06 workspace precedence flag env default"])
def test_tc_06_workspace_precedence(tmp_path: Path, _) -> None:
    """TC-06 workspace precedence flag env default"""
    assert run(tmp_path, "init").returncode == 0
    # Run 1: flag beats CAREER_WORKSPACE.
    assert run(tmp_path, "init", "--workspace", str(tmp_path / "other")).returncode == 0
    assert_initialised(tmp_path / "other")
    # Run 2: flag beats a different env value; env folder is not created.
    result = run(tmp_path, "init", "--workspace", str(tmp_path / "other2"), CAREER_WORKSPACE=str(tmp_path / "envws"))
    assert result.returncode == 0, result.stderr
    assert_initialised(tmp_path / "other2")
    assert not (tmp_path / "envws").exists()
    # Run 3: env beats default.
    assert run(tmp_path, "init", CAREER_WORKSPACE=str(tmp_path / "envonly")).returncode == 0
    assert_initialised(tmp_path / "envonly")
    # Run 4: default workspace/ under the current folder.
    d = tmp_path / "d"
    d.mkdir()
    assert run(tmp_path, "init", cwd=d, CAREER_WORKSPACE=None).returncode == 0
    assert_initialised(d / "workspace")


@pytest.mark.parametrize("_", [None], ids=["TC-10 leftover tmp is removed at start"])
def test_tc_10_tmp_removed(tmp_path: Path, _) -> None:
    """TC-10 leftover tmp is removed at start"""
    assert run(tmp_path, "init").returncode == 0
    ws = tmp_path / "ws"
    before = (ws / "03_opportunities.csv").read_bytes()
    (ws / "03_opportunities.csv.tmp").write_text("partial", encoding="utf-8")
    result = run(tmp_path, "init")
    assert result.returncode == 0, result.stderr
    assert not (ws / "03_opportunities.csv.tmp").exists()
    assert (ws / "03_opportunities.csv").read_bytes() == before


@pytest.mark.parametrize("_", [None], ids=["TC-155 installed cli help from outside repo and no runtime deps"])
def test_tc_155_help_and_no_deps(tmp_path: Path, _) -> None:
    """TC-155 installed cli help from outside repo and no runtime deps"""
    result = run(tmp_path, "--help")
    assert result.returncode == 0, result.stderr
    assert "usage: career" in result.stdout
    assert "init" in result.stdout
    data = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["dependencies"] == []
