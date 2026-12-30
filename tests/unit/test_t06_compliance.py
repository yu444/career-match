"""Source scans for the UC-19 compliance guard and TC-124 (guide §5, TC-124, TC-149..TC-151)."""

from __future__ import annotations

import argparse
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

import pytest

from career.__main__ import _parser

CAREER = Path(__file__).resolve().parents[2] / "career"

BANNED_MODULES = frozenset(
    {
        "selenium",
        "playwright",
        "webbrowser",
        "smtplib",
        "imaplib",
        "socket",
        "subprocess",
        "http.client",
        "ftplib",
        "telnetlib",
        "importlib",
    }
)
BANNED_OS_NAMES = frozenset({"system", "popen"})
ALLOWED_HOSTS = frozenset(
    {"boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com", "api.adzuna.com", "127.0.0.1"}
)
# UC-20 prints this link for a person to read; no code fetches it.
FEEDBACK_URL = "https://github.com/yu444/career-match/issues"
EXPECTED_COMMANDS = frozenset(
    {"init", "check", "next", "targets", "fetch", "import", "gate", "approve", "verify", "final", "applied", "status", "kpi", "match"}
)
FILE_EXTENSIONS = frozenset({"md", "py", "txt", "csv", "json", "toml", "cfg", "ini", "yml", "yaml", "html", "log", "xml"})

URL_HOST_RE = re.compile(r"://([A-Za-z0-9.-]+)")
DOTTED_RE = re.compile(r"(?<![A-Za-z0-9_.-])[a-z0-9-]+(?:\.[a-z0-9-]+)+(?![A-Za-z0-9_.-])")
IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


def _banned_imports(tree: ast.AST) -> list[str]:
    """Return every import that names a banned module or a banned ``os`` function."""
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if any(alias.name == banned or alias.name.startswith(banned + ".") for banned in BANNED_MODULES):
                    hits.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [module] if module else []
            names.extend(f"{module}.{alias.name}" if module else alias.name for alias in node.names)
            for name in names:
                if any(name == banned or name.startswith(banned + ".") for banned in BANNED_MODULES):
                    hits.append(name)
            if module == "os":
                for alias in node.names:
                    if alias.name in BANNED_OS_NAMES or alias.name.startswith(("exec", "spawn")):
                        hits.append(f"os.{alias.name}")
    return hits


def _banned_calls(tree: ast.AST) -> list[str]:
    """Return every call to ``__import__`` or a banned ``os`` function."""
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "__import__":
            hits.append("__import__")
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "os":
            if func.attr in BANNED_OS_NAMES or func.attr.startswith(("exec", "spawn")):
                hits.append(f"os.{func.attr}")
    return hits


def scan_banned(source: str) -> list[str]:
    """Return every banned import or call in one source string."""
    tree = ast.parse(source)
    return _banned_imports(tree) + _banned_calls(tree)


def urllib_request_hits(source: str) -> bool:
    """Return True when a source string imports ``urllib.request``."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(alias.name == "urllib.request" for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module == "urllib.request":
                return True
            if node.module == "urllib" and any(alias.name == "request" for alias in node.names):
                return True
    return False


def host_candidates(text: str) -> set[str]:
    """Return the host candidates in ``text``, per the TC-151 rules."""
    hosts = {match.lower() for match in URL_HOST_RE.findall(text)}
    hosts.update(IPV4_RE.findall(text))
    for token in DOTTED_RE.findall(text):
        first, last = token.split(".", 1)[0], token.rsplit(".", 1)[-1]
        if len(last) < 2 or not last.isalpha():
            continue
        if last in FILE_EXTENSIONS:
            continue
        if first == "career" or first in sys.stdlib_module_names:
            continue
        hosts.add(token)
    return hosts


def _strings_and_comments(path: Path) -> str:
    """Return every string constant and comment in one source file."""
    source = path.read_text(encoding="utf-8")
    pieces = [node.value for node in ast.walk(ast.parse(source))
              if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    pieces.extend(token.string for token in tokenize.generate_tokens(io.StringIO(source).readline)
                  if token.type == tokenize.COMMENT)
    return "\n".join(pieces)


def _subcommands() -> set[str]:
    """Return the sub-command names of ``career``."""
    for action in _parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    raise AssertionError("career has no sub-commands")


@pytest.mark.parametrize(
    "source",
    [
        "import selenium",
        "import playwright",
        "import webbrowser",
        "import smtplib",
        "import imaplib",
        "import socket",
        "import subprocess",
        "from http import client",
        "import http.client",
        "import ftplib",
        "import telnetlib",
        "import importlib.util",
        "os.system('x')",
        "os.popen('x')",
        "os.execv('x', [])",
        "os.spawnv(0, 'x', [])",
        "__import__('x')",
        "from os import system",
        "from os import popen",
        "from os import execv",
        "from os import spawnv",
    ],
)
def test_banned_scanner_detects(source: str) -> None:
    """The scanner flags each banned module, call and ``from os`` name."""
    assert scan_banned(source)


def test_banned_scanner_allows_import_os() -> None:
    """``import os`` itself is allowed."""
    assert scan_banned("import os") == []


def test_tc149_no_banned_imports_or_calls() -> None:
    """TC-149 No career module imports a banned module or makes a banned call."""
    for path in CAREER.rglob("*.py"):
        assert scan_banned(path.read_text(encoding="utf-8")) == [], path


def test_urllib_scanner_detects() -> None:
    """The urllib scanner flags the ``from urllib import request`` form."""
    assert urllib_request_hits("from urllib import request")


def test_tc150_urllib_request_only_in_net() -> None:
    """TC-150 Only ``career/net.py`` imports ``urllib.request``."""
    files = {path.name for path in CAREER.rglob("*.py") if urllib_request_hits(path.read_text(encoding="utf-8"))}
    assert files == {"net.py"}


def test_host_scanner_detects() -> None:
    """The host scanner flags forged hosts and IPs but not file names or module names."""
    assert host_candidates('"https://evil.example.com/x"') == {"evil.example.com"}
    assert host_candidates('"10.0.0.1"') == {"10.0.0.1"}
    assert host_candidates('"www.linkedin.com"') == {"www.linkedin.com"}
    assert host_candidates('"jobs.example.info"') == {"jobs.example.info"}
    assert host_candidates('"x.example.gov"') == {"x.example.gov"}
    assert host_candidates('"06_feedback_log.md"') == set()
    assert host_candidates('"slop_words.txt"') == set()
    assert host_candidates('"urllib.request"') == set()


def test_tc151_only_allowed_hosts() -> None:
    """TC-151 Every host in a career string or comment is allow-listed, except the UC-20 link in commands.py."""
    found: set[str] = set()
    for path in CAREER.rglob("*.py"):
        text = _strings_and_comments(path)
        if path == CAREER / "commands.py":
            assert text.count(FEEDBACK_URL) == 1
            text = text.replace(FEEDBACK_URL + " ", "")
        found |= host_candidates(text)
    assert found <= ALLOWED_HOSTS, found - ALLOWED_HOSTS


def test_tc124_no_action_commands() -> None:
    """TC-124 The CLI exposes no submit, send, login or open-browser command."""
    names = _subcommands()
    assert names == EXPECTED_COMMANDS
    for name in names:
        for banned in ("submit", "send", "login", "browser", "email", "message"):
            assert banned not in name, name
        assert re.search(r"\bapply\b", name) is None, name
    helptext = _parser().format_help().lower()
    for banned in ("submit", "send", "login", "open-browser"):
        assert banned not in helptext, banned
