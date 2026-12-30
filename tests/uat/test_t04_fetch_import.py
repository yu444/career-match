"""UAT for T04: `career fetch ats|adzuna` and `career import` as real subprocesses against the fixture server."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import HANG, Routes
from test_t03_route import EVIDENCE, research_text, state_text, write_csv

GH_ACME = "/v1/boards/acme/jobs"
ADZ = "/v1/api/jobs/de/search/1"
ENV_DROP = ("PYTHONPATH", "CAREER_AGENT", "CAREER_FETCH_BASE", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "CAREER_ADZUNA_CAP")


def run(tmp_path: Path, base: str | None, *args: str, **extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ENV_DROP:
        env.pop(key, None)
    env.update(FORCE_COLOR="0", NO_COLOR="1", CAREER_TODAY="2026-12-07", CAREER_WORKSPACE=str(tmp_path / "ws"))
    if base:
        env["CAREER_FETCH_BASE"] = base
    env.update(extra)
    return subprocess.run(
        [sys.executable, "-m", "career", *args], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120
    )


def gh_jobs(*ids: int) -> tuple[int, bytes]:
    jobs = [
        {"id": i, "title": f"Data Engineer {i}", "absolute_url": f"https://jobs.example/{i}",
         "content": "&lt;p&gt;Build pipelines &amp; models&lt;/p&gt;"}
        for i in ids
    ]
    return 200, json.dumps({"jobs": jobs, "meta": {}}).encode()


def table(*rows: tuple[str, str, str]) -> str:
    text = research_text()
    head, _ = text.split("| company | vendor | token |")
    lines = "".join(f"| {c} | {v} | {t} |\n" for c, v, t in rows)
    return head + "| company | vendor | token |\n|---|---|---|\n" + lines


def w0(tmp_path: Path) -> Path:
    result = run(tmp_path, None, "init")
    assert result.returncode == 0, result.stderr
    return tmp_path / "ws"


def w1(tmp_path: Path, research: str | None = None) -> Path:
    ws = w0(tmp_path)
    (ws / "01_state_and_roadmap.md").write_text(state_text(), encoding="utf-8")
    (ws / "04_master_evidence.md").write_text(EVIDENCE, encoding="utf-8")
    (ws / "02_market_research.md").write_text(research or research_text(), encoding="utf-8")
    write_csv(ws)
    return ws


def front(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    return dict(line.split(": ", 1) for line in lines[1:end])


def jds(ws: Path, prefix: str = "") -> list[Path]:
    return sorted(p for p in (ws / "inbox" / "jds").iterdir() if p.name.startswith(prefix) and p.suffix == ".md")


def rows(ws: Path) -> list[dict[str, str]]:
    with (ws / "03_opportunities.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


KEYS = ["source", "vendor", "company", "job_id", "title", "url"]


def test_tc61_fetch_ats_saves_greenhouse(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-61 fetch ats saves two greenhouse postings with front matter."""
    ws = w1(tmp_path)
    fixture_routes.table[GH_ACME] = gh_jobs(101, 102)
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 2, skipped 0, failed 0")
    files = jds(ws, "greenhouse-acme-")
    assert [p.name for p in files] == ["greenhouse-acme-101.md", "greenhouse-acme-102.md"]
    for p in files:
        fm = front(p)
        assert list(fm) == KEYS
        assert fm["source"] == "ats" and fm["vendor"] == "greenhouse" and fm["company"] == "Acme"
        assert "Build pipelines & models" in p.read_text(encoding="utf-8")


def test_tc62_rerun_skips(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-62 second fetch ats run skips both saved postings."""
    w1(tmp_path)
    fixture_routes.table[GH_ACME] = gh_jobs(101, 102)
    assert run(tmp_path, fixture_server, "fetch", "ats").returncode == 0
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().endswith("saved 0, skipped 2, failed 0")


def test_tc63_empty_or_incomplete_refetched(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-63 an empty file and a file without job_id are both refetched."""
    ws = w1(tmp_path)
    fixture_routes.table[GH_ACME] = gh_jobs(101, 102)
    assert run(tmp_path, fixture_server, "fetch", "ats").returncode == 0
    first, second = jds(ws, "greenhouse-acme-")
    first.write_text("", encoding="utf-8")
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert "saved 1, skipped 1, failed 0" in result.stdout
    assert front(first)["job_id"] == "101"
    second.write_text("---\nsource: ats\nvendor: greenhouse\ncompany: Acme\n---\n\nold\n", encoding="utf-8")
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert "saved 1, skipped 1, failed 0" in result.stdout
    assert front(second)["job_id"] == "102"


@pytest.mark.parametrize("bad", [(404, b"nope"), (200, b"{bad"), HANG], ids=["http404", "badjson", "hang"])
def test_tc64_one_company_fails(tmp_path: Path, fixture_server: str, fixture_routes: Routes, bad: object) -> None:
    """TC-64 one failing company is reported, the other is saved, exit 3."""
    ws = w1(tmp_path, table(("Acme", "greenhouse", "acme"), ("Beta", "greenhouse", "beta")))
    fixture_routes.table[GH_ACME] = gh_jobs(101)
    fixture_routes.table["/v1/boards/beta/jobs"] = bad
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 3, result.stdout + result.stderr
    assert "failed Beta: " in result.stdout
    assert "saved 1, skipped 0, failed 1" in result.stdout
    assert [p.name for p in jds(ws)] == ["greenhouse-acme-101.md"]


def test_tc65_no_vendor_rows(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-65 a table with no vendor rows makes no request."""
    w1(tmp_path, research_text(vendor="").replace("| acme |", "|  |"))
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "saved 0, skipped 0, failed 0"
    assert fixture_routes.requests == []


def test_tc66_research_check_fails(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-66 failing research check exits 1 with no request."""
    w1(tmp_path, research_text(date_line=""))
    fixture_routes.table[GH_ACME] = gh_jobs(101)
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "refresh" in result.stdout.lower()
    assert fixture_routes.requests == []


def test_tc67_lever_and_ashby(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-67 lever and ashby postings are saved with the right vendor."""
    ws = w1(tmp_path, table(("Lev Co", "lever", "levco"), ("Ash Co", "ashby", "ashco")))
    fixture_routes.table["/v0/postings/levco"] = (200, json.dumps(
        [{"id": "lv1", "text": "Lever Role", "hostedUrl": "https://jobs.example/lv1", "descriptionPlain": "Do work"}]
    ).encode())
    fixture_routes.table["/posting-api/job-board/ashco"] = (200, json.dumps(
        {"jobs": [{"id": "as1", "title": "Ashby Role", "jobUrl": "https://jobs.example/as1",
                   "descriptionPlain": "Do work"}], "apiVersion": "1"}
    ).encode())
    result = run(tmp_path, fixture_server, "fetch", "ats")
    assert result.returncode == 0, result.stdout + result.stderr
    lever = front(ws / "inbox" / "jds" / "lever-lev-co-lv1.md")
    ashby = front(ws / "inbox" / "jds" / "ashby-ash-co-as1.md")
    assert lever["vendor"] == "lever" and lever["title"] == "Lever Role"
    assert ashby["vendor"] == "ashby" and ashby["url"] == "https://jobs.example/as1"


def adz_body(*ids: str) -> tuple[int, bytes]:
    results = [{"id": i, "title": f"Analyst {i}", "redirect_url": f"https://jobs.example/{i}",
                "description": "Analyse data", "company": {"display_name": "Gamma"}} for i in ids]
    return 200, json.dumps({"results": results}).encode()


KEYS_ENV = {"ADZUNA_APP_ID": "T04SECRETID7", "ADZUNA_APP_KEY": "T04SECRETKEY7"}


def adzuna(tmp_path: Path, base: str, **extra: str) -> subprocess.CompletedProcess:
    return run(tmp_path, base, "fetch", "adzuna", "--country", "de", "--what", "data", "--where", "Berlin", **extra)


def test_tc70_adzuna_saves(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-70 fetch adzuna saves three results and writes the counter."""
    ws = w1(tmp_path)
    fixture_routes.table[ADZ] = adz_body("a1", "a2", "a3")
    result = adzuna(tmp_path, fixture_server, **KEYS_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    files = jds(ws, "adzuna-")
    assert len(files) == 3
    for p in files:
        fm = front(p)
        assert fm["source"] == "adzuna" and fm["vendor"] == "adzuna"
    assert (ws / ".adzuna_count").read_text(encoding="utf-8") == '{"date":"2026-12-07","count":1}'


def test_tc71_keys_missing(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-71 missing Adzuna keys exit 3 with no request."""
    w1(tmp_path)
    fixture_routes.table[ADZ] = adz_body("a1")
    result = adzuna(tmp_path, fixture_server)
    assert result.returncode == 3
    assert result.stderr.strip()
    assert fixture_routes.requests == []


def test_tc72_daily_cap(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-72 the third run over a cap of 2 is refused without a request."""
    w1(tmp_path)
    fixture_routes.table[ADZ] = adz_body("a1")
    for _ in range(2):
        assert adzuna(tmp_path, fixture_server, CAREER_ADZUNA_CAP="2", **KEYS_ENV).returncode == 0
    result = adzuna(tmp_path, fixture_server, CAREER_ADZUNA_CAP="2", **KEYS_ENV)
    assert result.returncode == 3
    assert "daily cap reached (2)" in result.stderr
    assert result.stdout == ""
    assert fixture_routes.requests == [ADZ, ADZ]


def test_tc73_new_day_resets(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-73 yesterday's full counter resets to today's count 1."""
    ws = w1(tmp_path)
    (ws / ".adzuna_count").write_text('{"date":"2026-12-06","count":50}', encoding="utf-8")
    fixture_routes.table[ADZ] = adz_body("a1")
    result = adzuna(tmp_path, fixture_server, **KEYS_ENV)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (ws / ".adzuna_count").read_text(encoding="utf-8") == '{"date":"2026-12-07","count":1}'


def test_tc75_keys_never_leak(tmp_path: Path, fixture_server: str, fixture_routes: Routes) -> None:
    """TC-75 Adzuna keys appear in no output and no workspace file."""
    ws = w1(tmp_path)
    fixture_routes.table[ADZ] = adz_body("a1")
    ok = adzuna(tmp_path, fixture_server, **KEYS_ENV)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    fixture_routes.table[ADZ] = (500, b"boom")
    bad = adzuna(tmp_path, fixture_server, **KEYS_ENV)
    assert bad.returncode == 3
    assert fixture_routes.requests == [ADZ, ADZ]
    for secret in KEYS_ENV.values():
        for out in (ok.stdout, ok.stderr, bad.stdout, bad.stderr):
            assert secret not in out
        for p in ws.rglob("*"):
            if p.is_file():
                assert secret.encode() not in p.read_bytes(), p


def test_tc77_import_manual_file(tmp_path: Path) -> None:
    """TC-77 a plain inbox file becomes a NEW manual row."""
    ws = w0(tmp_path)
    (ws / "inbox" / "jds" / "foo-bar.md").write_text("Data role\n", encoding="utf-8")
    result = run(tmp_path, None, "import")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("added 1")
    (row,) = rows(ws)
    assert row["id"] == "foo-bar" and row["source"] == "manual" and row["status"] == "NEW"
    assert row["company"] == row["title"] == row["url"] == ""


def test_tc78_import_front_matter(tmp_path: Path) -> None:
    """TC-78 a fetched file's front matter fills the row."""
    ws = w0(tmp_path)
    (ws / "inbox" / "jds" / "greenhouse-acme-101.md").write_text(
        "---\nsource: ats\nvendor: greenhouse\ncompany: Acme\njob_id: 101\ntitle: Data Engineer\n"
        "url: https://jobs.example/101\n---\n\nBody\n", encoding="utf-8")
    result = run(tmp_path, None, "import")
    assert result.returncode == 0, result.stderr
    (row,) = rows(ws)
    assert (row["source"], row["company"], row["title"], row["url"]) == (
        "ats", "Acme", "Data Engineer", "https://jobs.example/101")


def test_tc80_unsupported_formats(tmp_path: Path) -> None:
    """TC-80 pdf and docx files are skipped with a message and no rows."""
    ws = w0(tmp_path)
    (ws / "inbox" / "jds" / "x.pdf").write_bytes(b"%PDF-1.4")
    (ws / "inbox" / "jds" / "y.docx").write_bytes(b"PK")
    result = run(tmp_path, None, "import")
    assert result.returncode == 0, result.stderr
    assert "skipped x.pdf: unsupported format" in result.stdout
    assert "skipped y.docx: unsupported format" in result.stdout
    assert rows(ws) == []


def test_tc81_import_rerun(tmp_path: Path) -> None:
    """TC-81 a second import adds nothing."""
    ws = w0(tmp_path)
    (ws / "inbox" / "jds" / "foo-bar.md").write_text("Data role\n", encoding="utf-8")
    assert run(tmp_path, None, "import").returncode == 0
    result = run(tmp_path, None, "import")
    assert result.returncode == 0
    assert result.stdout.strip() == "added 0"
    assert len(rows(ws)) == 1
