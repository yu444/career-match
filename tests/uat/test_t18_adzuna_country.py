"""UAT for T18: the user chooses the Adzuna country; real subprocesses against the fixture server."""

from __future__ import annotations

from pathlib import Path

from conftest import Routes
from test_t04_fetch_import import KEYS_ENV, adz_body, jds, run, w1

CODES = "at,au,be,br,ca,ch,de,es,fr,gb,in,it,mx,nl,nz,pl,sg,us,za"
DE = "/v1/api/jobs/de/search/1"
US = "/v1/api/jobs/us/search/1"
QUERY = ("--what", "data", "--where", "Berlin")


def test_tc208_country_in_request_path(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-208 the request goes to the chosen country, upper or lower case."""
    ws = w1(tmp_path)
    fixture_routes.table[DE] = adz_body("d1")
    fixture_routes.table[US] = adz_body("u1")
    for code in ("de", "US"):
        result = run(tmp_path, fixture_server, "fetch", "adzuna", "--country", code, *QUERY, **KEYS_ENV)
        assert result.returncode == 0, result.stdout + result.stderr
    assert fixture_routes.requests == [DE, US]
    assert [p.name for p in jds(ws, "adzuna-")] == ["adzuna-gamma-d1.md", "adzuna-gamma-u1.md"]


def test_tc209_country_required(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-209 a missing or unknown country exits 2 with the codes and no request; help lists the codes."""
    ws = w1(tmp_path)
    counter = ws / ".adzuna_count"
    counter.write_text('{"date":"2026-12-07","count":3}', encoding="utf-8")
    before = counter.read_bytes()
    for country in ((), ("--country", "xx")):
        result = run(tmp_path, fixture_server, "fetch", "adzuna", *country, *QUERY, **KEYS_ENV)
        assert result.returncode == 2, result.stdout + result.stderr
        assert CODES in result.stderr
        assert fixture_routes.requests == []
        assert counter.read_bytes() == before
    helped = run(tmp_path, fixture_server, "fetch", "adzuna", "--help", **KEYS_ENV)
    assert helped.returncode == 0, helped.stderr
    assert CODES in helped.stdout
    assert "place, e.g. berlin" in " ".join(helped.stdout.split())
