"""Unit tests for the network guard (:mod:`career.net`, guide §5)."""

from __future__ import annotations

import urllib.error

import pytest

from career import NetError, net


class Recorder:
    """Record transport calls and return a fixed body or raise a fixed error."""

    def __init__(self, body: bytes = b"ok", error: BaseException | None = None) -> None:
        self.body = body
        self.error = error
        self.calls: list[tuple[str, float]] = []

    def __call__(self, url: str, timeout: float) -> bytes:
        self.calls.append((url, timeout))
        if self.error is not None:
            raise self.error
        return self.body


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CAREER_FETCH_BASE", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "CAREER_ADZUNA_CAP"):
        monkeypatch.delenv(name, raising=False)


def install(monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> None:
    monkeypatch.setattr(net, "_open", recorder)


def test_tc152_disallowed_hosts_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-152 an unknown host and a lookalike suffix host are refused before transport."""
    recorder = Recorder()
    install(monkeypatch, recorder)
    for url in ("https://www.linkedin.com/jobs", "https://api.lever.co.evil.com/x"):
        with pytest.raises(NetError):
            net.fetch(url)
    assert recorder.calls == []


def test_tc153_localhost_needs_local_base(monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-153 a loopback URL is refused unless CAREER_FETCH_BASE is a 127.0.0.1 base."""
    recorder = Recorder()
    install(monkeypatch, recorder)
    with pytest.raises(NetError):
        net.fetch("http://127.0.0.1:1/x")
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://example.com")
    with pytest.raises(NetError):
        net.fetch("http://127.0.0.1:1/x")
    assert recorder.calls == []


def test_example_base_does_not_open_example(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://example.com")
    with pytest.raises(NetError):
        net.fetch("http://example.com/x")
    assert recorder.calls == []


def test_allowed_hosts_call_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    for host in sorted(net.ALLOWED_HOSTS):
        url = f"https://{host}/p"
        assert net.fetch(url) == b"ok"
        assert recorder.calls[-1] == (url, 10)


def test_http_scheme_refused_for_vendor(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    with pytest.raises(NetError):
        net.fetch("http://api.lever.co/x")
    assert recorder.calls == []


def test_local_base_allows_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:5000")
    assert net.fetch("http://127.0.0.1:5000/v1/x") == b"ok"
    assert recorder.calls == [("http://127.0.0.1:5000/v1/x", 10)]


def test_local_base_port_prefix_trick(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:5")
    with pytest.raises(NetError):
        net.fetch("http://127.0.0.1:5000/x")
    assert recorder.calls == []


def test_http_error_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    error = urllib.error.HTTPError("https://api.lever.co/x", 404, "Not Found", None, None)
    install(monkeypatch, Recorder(error=error))
    with pytest.raises(NetError) as excinfo:
        net.fetch("https://api.lever.co/x")
    assert str(excinfo.value) == "HTTP 404"


def test_timeout_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, Recorder(error=TimeoutError()))
    with pytest.raises(NetError) as excinfo:
        net.fetch("https://api.lever.co/x")
    assert str(excinfo.value) == "timeout"

    install(monkeypatch, Recorder(error=urllib.error.URLError(TimeoutError())))
    with pytest.raises(NetError) as excinfo:
        net.fetch("https://api.lever.co/x")
    assert str(excinfo.value) == "timeout"


def test_urlerror_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, Recorder(error=urllib.error.URLError("refused")))
    with pytest.raises(NetError) as excinfo:
        net.fetch("https://api.lever.co/x")
    assert "refused" in str(excinfo.value)


def test_error_has_no_query(monkeypatch: pytest.MonkeyPatch) -> None:
    url = "https://api.adzuna.com/x?app_key=SECRETKEY9"
    install(monkeypatch, Recorder(error=urllib.error.HTTPError(url, 500, "Server Error", None, None)))
    with pytest.raises(NetError) as excinfo:
        net.fetch(url)
    assert "SECRETKEY9" not in str(excinfo.value)


def test_custom_timeout_forwarded(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    net.fetch("https://api.lever.co/x", timeout=3)
    assert recorder.calls == [("https://api.lever.co/x", 3)]


def test_local_base_with_trailing_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:5000/")
    assert net.fetch("http://127.0.0.1:5000/v1/x") == b"ok"
    assert recorder.calls == [("http://127.0.0.1:5000/v1/x", 10)]


def test_oserror_maps_to_class_name(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, Recorder(error=ConnectionResetError()))
    with pytest.raises(NetError) as excinfo:
        net.fetch("https://api.lever.co/x")
    assert str(excinfo.value) == "ConnectionResetError"


def test_hostless_url_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder()
    install(monkeypatch, recorder)
    with pytest.raises(NetError):
        net.fetch("not-a-url")
    assert recorder.calls == []
