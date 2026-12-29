"""UAT fixtures: a local fixture server owned by this suite (docs/02_test_cases.md Common setup)."""

from __future__ import annotations

import http.server
import os
import threading
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest

BODY = b"career-fixture-ok"
READY_TIMEOUT = 5.0
HANG = "hang"


@dataclass
class Routes:
    """Per-test route table (path -> (status, body) or HANG) and recorded vendor request paths."""

    table: dict[str, object] = field(default_factory=dict)
    requests: list[str] = field(default_factory=list)
    agents: list[str] = field(default_factory=list)
    release: threading.Event = field(default_factory=threading.Event)


class _FixtureHandler(http.server.BaseHTTPRequestHandler):
    routes: Routes

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/":
            status, body = 200, BODY
        else:
            self.routes.requests.append(path)
            self.routes.agents.append(self.headers.get("User-Agent", ""))
            entry = self.routes.table.get(path, (404, b"not found"))
            if entry == HANG:
                self.routes.release.wait()
                return
            status, body = entry  # type: ignore[misc]
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture()
def fixture_routes() -> Routes:
    """The mutable route table and request log of this test's fixture server."""
    return Routes()


@pytest.fixture()
def fixture_server(fixture_routes: Routes) -> Iterator[str]:
    """Start our own server on 127.0.0.1, probe it, then stop it.

    The factory gate assigns PORT; without it the OS chooses an ephemeral port
    (docs/02 Common setup). Binding fails loudly if the port is already taken,
    so a running server is never reused.
    """
    port = int(os.environ["PORT"]) if os.environ.get("PORT") else 0
    handler = type("Handler", (_FixtureHandler,), {"routes": fixture_routes})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    base = f"http://{host}:{port}"
    deadline = time.monotonic() + READY_TIMEOUT
    while True:
        try:
            with urllib.request.urlopen(base + "/", timeout=1) as response:
                assert response.read() == BODY
            break
        except OSError:
            if time.monotonic() >= deadline:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                raise
            time.sleep(0.01)
    try:
        yield base
    finally:
        fixture_routes.release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
