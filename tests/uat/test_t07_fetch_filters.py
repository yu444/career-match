"""UAT for T07: `career fetch ats --where/--what` filters as real subprocesses against the fixture server.

Cases: TC-171 location filter, TC-172 title filter, TC-173 Lever/Ashby secondary locations,
TC-174 rerun counts, TC-175 no filter keeps the old output.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import Routes
from test_t04_fetch_import import GH_ACME, jds, run, table, w1


def gh(*jobs: tuple[int, str, str]) -> tuple[int, bytes]:
    body = [
        {"id": i, "title": title, "absolute_url": f"https://jobs.example/{i}", "content": "Do work",
         "location": {"name": location}}
        for i, title, location in jobs
    ]
    return 200, json.dumps({"jobs": body, "meta": {}}).encode()


THREE_CITIES = gh((1, "Engineer A", "Singapore"), (2, "Engineer B", "Sydney, Australia"), (3, "Engineer C", "New York"))


def test_tc171_where_filter(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-171 --where keeps only postings whose location matches, case-insensitive."""
    ws = w1(tmp_path)
    fixture_routes.table[GH_ACME] = THREE_CITIES
    result = run(tmp_path, fixture_server, "fetch", "ats", "--where", "singapore", "--where", "sydney")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 2, skipped 0, failed 0, filtered 1")
    assert [p.name for p in jds(ws, "greenhouse-acme-")] == ["greenhouse-acme-1.md", "greenhouse-acme-2.md"]


def test_tc172_what_filter(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-172 --what keeps only postings whose title matches; combined with --where."""
    ws = w1(tmp_path)
    fixture_routes.table[GH_ACME] = gh(
        (1, "Applied AI Engineer", "Singapore"), (2, "Account Executive", "Singapore"),
        (3, "Forward Deployed Engineer", "Singapore"),
    )
    result = run(tmp_path, fixture_server, "fetch", "ats", "--where", "Singapore",
                 "--what", "ai engineer", "--what", "deployed")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 2, skipped 0, failed 0, filtered 1")
    assert [p.name for p in jds(ws, "greenhouse-acme-")] == ["greenhouse-acme-1.md", "greenhouse-acme-3.md"]


def test_tc173_secondary_locations(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-173 Lever allLocations and Ashby secondaryLocations match; a posting without location never does."""
    ws = w1(tmp_path, table(("Lev Co", "lever", "levco"), ("Ash Co", "ashby", "ashco")))
    fixture_routes.table["/v0/postings/levco"] = (200, json.dumps([
        {"id": "lv1", "text": "Lever Role", "hostedUrl": "https://jobs.example/lv1", "descriptionPlain": "x",
         "categories": {"location": "New York", "allLocations": ["New York", "Singapore"]}},
    ]).encode())
    fixture_routes.table["/posting-api/job-board/ashco"] = (200, json.dumps({"jobs": [
        {"id": "as1", "title": "Ashby Role", "jobUrl": "https://jobs.example/as1", "descriptionPlain": "x",
         "location": "San Francisco", "secondaryLocations": [{"location": "Singapore"}]},
        {"id": "as2", "title": "No Place", "jobUrl": "https://jobs.example/as2", "descriptionPlain": "x"},
    ]}).encode())
    result = run(tmp_path, fixture_server, "fetch", "ats", "--where", "singapore")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 2, skipped 0, failed 0, filtered 1")
    names = [p.name for p in jds(ws)]
    assert "lever-lev-co-lv1.md" in names and "ashby-ash-co-as1.md" in names
    assert "ashby-ash-co-as2.md" not in names


def test_tc174_rerun_filtered_not_skipped(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-174 a filtered posting is never counted as skipped on a rerun."""
    w1(tmp_path)
    fixture_routes.table[GH_ACME] = THREE_CITIES
    args = ("fetch", "ats", "--where", "singapore", "--where", "sydney")
    assert run(tmp_path, fixture_server, *args).returncode == 0
    result = run(tmp_path, fixture_server, *args)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 0, skipped 2, failed 0, filtered 1")


def test_tc175_no_filter_unchanged(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-175 without flags every posting is kept and the line has no filtered part."""
    ws = w1(tmp_path)
    fixture_routes.table[GH_ACME] = THREE_CITIES
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 3, skipped 0, failed 0")
    assert "filtered" not in result.stdout
    assert len(jds(ws, "greenhouse-acme-")) == 3


def test_tc176_user_agent(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-176 vendor requests name the tool, never urllib's default agent."""
    w1(tmp_path)
    fixture_routes.table[GH_ACME] = THREE_CITIES
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    assert fixture_routes.agents and all(a.startswith("career-agent/") for a in fixture_routes.agents)
