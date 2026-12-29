"""Scaffold unit test: the package imports and the CLI parser is wired."""

import pytest

from career import __version__
from career.__main__ import main


def test_package_version() -> None:
    assert __version__ == "0.1.0"


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "usage: career" in capsys.readouterr().out
