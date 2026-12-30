"""Unit tests for the ATS and Adzuna fetchers (guide §5)."""

from __future__ import annotations

import json
import urllib.parse
from datetime import date
from pathlib import Path

import pytest

from career import NetError, checks, commands, fetch
from career import ws as ws_mod

TODAY = date(2026, 12, 7)
GREENHOUSE_PATH = "/v1/boards/acme/jobs"
ADZUNA_PATH = "/v1/api/jobs/de/search/1"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CAREER_FETCH_BASE", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "CAREER_ADZUNA_CAP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CAREER_TODAY", TODAY.isoformat())
    monkeypatch.setattr(fetch, "PAUSE", 0)


class FakeFetch:
    """Serve response bytes or raise by URL path and record every URL."""

    def __init__(self, routes: dict[str, bytes | BaseException], on_call=None) -> None:
        self.routes = routes
        self.urls: list[str] = []
        self.on_call = on_call

    def __call__(self, url: str, timeout: float = 10) -> bytes:
        self.urls.append(url)
        if self.on_call is not None:
            self.on_call(url)
        value = self.routes[urllib.parse.urlsplit(url).path]
        if isinstance(value, BaseException):
            raise value
        return value


def table(*rows: tuple[str, str, str]) -> str:
    header = "| company | vendor | token |\n|---|---|---|"
    return "\n".join([header, *(f"| {company} | {vendor} | {token} |" for company, vendor, token in rows)])


def research_text(rows: tuple[tuple[str, str, str], ...]) -> str:
    lines = ["# Market research", "", "Last refreshed: 2026-12-01", ""]
    for name in checks.RESEARCH_SECTIONS:
        lines.extend([f"## {name}", ""])
        if name == "Compensation benchmarks":
            lines.extend(["- Data Engineer EUR 140000-170000 https://salaries.example/de", ""])
        elif name == "Target companies":
            lines.extend([table(*rows), ""])
        else:
            lines.extend(["Data.", ""])
    return "\n".join(lines) + "\n"


def make_ws(base: Path, *rows: tuple[str, str, str]) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, research_text(rows))
    return ws


def invalid_ws(base: Path, *rows: tuple[str, str, str]) -> Path:
    ws = base / "ws"
    commands.cmd_init(ws)
    text = "# Market research\n\n## Target companies\n\n" + table(*rows) + "\n"
    ws_mod.atomic_write(ws / checks.RESEARCH_FILE, text)
    return ws


def greenhouse_body(*jobs: tuple[object, str, str, str]) -> bytes:
    return json.dumps(
        {
            "jobs": [
                {"id": ident, "title": title, "absolute_url": url, "content": content}
                for ident, title, url, content in jobs
            ]
        }
    ).encode()


TWO_JOBS = (
    (101, "Data Engineer", "https://boards.example/101", "&lt;p&gt;Hi &amp; bye&lt;/p&gt;"),
    (102, "Analyst", "https://boards.example/102", "<p>Plain</p>"),
)


def adzuna_body(*results: dict[str, object]) -> bytes:
    return json.dumps({"results": list(results)}).encode()


def adzuna_result(ident: object, company: object = {"display_name": "Acme Pte"}) -> dict[str, object]:
    return {
        "id": ident,
        "title": f"Job {ident}",
        "redirect_url": f"https://adzuna.example/{ident}",
        "description": "Description",
        "company": company,
    }


def saved_files(ws: Path) -> list[Path]:
    return sorted((ws / "inbox" / "jds").glob("*.md"))


def front_of(path: Path) -> dict[str, str] | None:
    return fetch.parse_front_matter(path.read_text(encoding="utf-8"))


def test_tc68_slug_rule() -> None:
    """TC-68 the slug rule lower-cases and collapses each non-alphanumeric run."""
    assert fetch.slug("Acme Corp. (SG)") == "acme-corp-sg"
    assert fetch.slug("--A_b--") == "a-b"


def test_greenhouse_saves_front_matter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    assert fetch.fetch_ats(ws) == fetch.Result(2, 0, [])

    files = saved_files(ws)
    assert [path.name for path in files] == ["greenhouse-acme-101.md", "greenhouse-acme-102.md"]
    text = files[0].read_text(encoding="utf-8")
    front = fetch.parse_front_matter(text)
    assert front is not None
    assert list(front) == list(fetch.FRONT_KEYS)
    assert front == {
        "source": "ats",
        "vendor": "greenhouse",
        "company": "Acme",
        "job_id": "101",
        "title": "Data Engineer",
        "url": "https://boards.example/101",
    }
    assert text.startswith(
        "---\nsource: ats\nvendor: greenhouse\ncompany: Acme\njob_id: 101\n"
        "title: Data Engineer\nurl: https://boards.example/101\n---\n\n"
    )
    assert fake.urls == ["https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"]


def test_greenhouse_html_unescaped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(TWO_JOBS[0])})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    fetch.fetch_ats(ws)

    text = saved_files(ws)[0].read_text(encoding="utf-8")
    assert "Hi & bye" in text
    assert "<p>" not in text


def test_lever_and_ashby_vendor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lever = json.dumps(
        [{"id": 11, "text": "Lever Job", "hostedUrl": "https://lever.example/11", "descriptionPlain": "Lever body"}]
    ).encode()
    ashby = json.dumps(
        {"jobs": [{"id": 21, "title": "Ashby Job", "jobUrl": "https://ashby.example/21",
                   "descriptionPlain": "Ashby body"}]}
    ).encode()
    fake = FakeFetch({"/v0/postings/lever-token": lever, "/posting-api/job-board/ashby-token": ashby})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Lever Co", "lever", "lever-token"), ("Ashby Co", "ashby", "ashby-token"))

    assert fetch.fetch_ats(ws) == fetch.Result(2, 0, [])

    files = {path.name: front_of(path) for path in saved_files(ws)}
    assert files["lever-lever-co-11.md"] == {
        "source": "ats",
        "vendor": "lever",
        "company": "Lever Co",
        "job_id": "11",
        "title": "Lever Job",
        "url": "https://lever.example/11",
    }
    assert files["ashby-ashby-co-21.md"] == {
        "source": "ats",
        "vendor": "ashby",
        "company": "Ashby Co",
        "job_id": "21",
        "title": "Ashby Job",
        "url": "https://ashby.example/21",
    }


def test_rerun_skips(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    assert fetch.fetch_ats(ws) == fetch.Result(2, 0, [])
    before = {path.name: path.read_bytes() for path in saved_files(ws)}

    assert fetch.fetch_ats(ws) == fetch.Result(0, 2, [])
    assert {path.name: path.read_bytes() for path in saved_files(ws)} == before


def test_empty_file_refetched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))
    fetch.fetch_ats(ws)
    ws_mod.atomic_write(saved_files(ws)[0], "")

    result = fetch.fetch_ats(ws)

    assert (result.saved, result.skipped) == (1, 1)
    assert saved_files(ws)[0].read_text(encoding="utf-8") != ""


def test_missing_job_id_refetched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))
    fetch.fetch_ats(ws)
    path = saved_files(ws)[0]
    ws_mod.atomic_write(path, path.read_text(encoding="utf-8").replace("job_id: 101\n", ""))

    result = fetch.fetch_ats(ws)

    assert (result.saved, result.skipped) == (1, 1)
    front = front_of(path)
    assert front is not None and front["job_id"] == "101"


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (NetError("HTTP 404"), "HTTP 404"),
        (b"{not json", "bad JSON"),
        (b"\xff\xfe", "bad JSON"),
        (NetError("timeout"), "timeout"),
        (b'{"x":1}', "unexpected response"),
    ],
    ids=["http-404", "bad-json", "invalid-utf8", "timeout", "unexpected"],
)
def test_failure_kinds_continue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: bytes | BaseException, reason: str
) -> None:
    fake = FakeFetch(
        {
            "/v1/boards/bad/jobs": bad,
            "/v1/boards/good/jobs": greenhouse_body(TWO_JOBS[0]),
        }
    )
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Bad Co", "greenhouse", "bad"), ("Good Co", "greenhouse", "good"))

    result = fetch.fetch_ats(ws)

    assert (result.saved, result.skipped) == (1, 0)
    assert result.failed == [f"Bad Co: {reason}"]


def test_no_vendor_rows_no_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Beta", "", ""))

    assert fetch.fetch_ats(ws) == fetch.Result(0, 0, [])
    assert fake.urls == []


def test_pause_between_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(fetch, "PAUSE", 1.0)
    monkeypatch.setattr(fetch.time, "sleep", sleeps.append)
    fake = FakeFetch(
        {
            "/v1/boards/one/jobs": greenhouse_body(TWO_JOBS[0]),
            "/v1/boards/two/jobs": greenhouse_body(TWO_JOBS[1]),
        }
    )
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("One", "greenhouse", "one"), ("Two", "greenhouse", "two"))

    fetch.fetch_ats(ws)

    assert sleeps == [1.0]


def test_fetch_base_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:9")
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(TWO_JOBS[0])})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    fetch.fetch_ats(ws)

    assert fake.urls == ["http://127.0.0.1:9/v1/boards/acme/jobs?content=true"]


def test_token_quoted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({"/v1/boards/a%20b%2Fc/jobs": greenhouse_body()})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "a b/c"))

    fetch.fetch_ats(ws)

    assert fake.urls == ["https://boards-api.greenhouse.io/v1/boards/a%20b%2Fc/jobs?content=true"]


def test_front_matter_newline_flattened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    job = (1, "A\nB", "https://boards.example/1", "Body")
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(job)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    fetch.fetch_ats(ws)

    text = saved_files(ws)[0].read_text(encoding="utf-8")
    assert "title: A B\n" in text
    front = fetch.parse_front_matter(text)
    assert front is not None and len(front) == 6


def test_duplicate_posting_saved_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(TWO_JOBS[0], TWO_JOBS[0])})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    assert fetch.fetch_ats(ws) == fetch.Result(1, 1, [])


def test_cmd_fetch_ats_research_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = invalid_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    assert commands.cmd_fetch(ws, "ats") == 1
    assert "missing Last refreshed" in capsys.readouterr().out
    assert fake.urls == []


def test_cmd_fetch_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeFetch(
        {
            "/v1/boards/bad/jobs": NetError("HTTP 404"),
            "/v1/boards/good/jobs": greenhouse_body(TWO_JOBS[0]),
        }
    )
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Bad Co", "greenhouse", "bad"), ("Good Co", "greenhouse", "good"))
    capsys.readouterr()

    assert commands.cmd_fetch(ws, "ats") == 3
    assert capsys.readouterr().out.splitlines() == ["failed Bad Co: HTTP 404", "saved 1, skipped 0, failed 1"]


def test_adzuna_saves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result(1), adzuna_result(2), adzuna_result(3))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(3, 0, [])

    files = saved_files(ws)
    assert [path.name for path in files] == ["adzuna-acme-pte-1.md", "adzuna-acme-pte-2.md", "adzuna-acme-pte-3.md"]
    front = front_of(files[0])
    assert front is not None
    assert front["source"] == "adzuna"
    assert front["vendor"] == "adzuna"
    assert (ws / fetch.COUNT_FILE).read_text(encoding="utf-8") == '{"date":"2026-12-07","count":1}'


@pytest.mark.parametrize(
    "keys",
    [{}, {"ADZUNA_APP_ID": "id1"}, {"ADZUNA_APP_KEY": "key1"}],
    ids=["none", "only-id", "only-key"],
)
def test_adzuna_keys_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, keys: dict[str, str]
) -> None:
    for name, value in keys.items():
        monkeypatch.setenv(name, value)
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    with pytest.raises(NetError):
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")

    assert fake.urls == []
    assert not (ws / fetch.COUNT_FILE).exists()


def test_adzuna_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    monkeypatch.setenv("CAREER_ADZUNA_CAP", "2")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result(1))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(1, 0, [])
    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(0, 1, [])
    with pytest.raises(NetError) as excinfo:
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    assert str(excinfo.value) == "daily cap reached (2)"
    assert len(fake.urls) == 2
    assert json.loads((ws / fetch.COUNT_FILE).read_text(encoding="utf-8"))["count"] == 2


def test_adzuna_cap_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    monkeypatch.setenv("CAREER_ADZUNA_CAP", "0")
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    with pytest.raises(NetError):
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    assert fake.urls == []


@pytest.mark.parametrize("cap", ["abc", "-1"])
def test_adzuna_cap_invalid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cap: str) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    monkeypatch.setenv("CAREER_ADZUNA_CAP", cap)
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    with pytest.raises(NetError):
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    assert fake.urls == []


def test_adzuna_new_day_resets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result(1))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)
    ws_mod.atomic_write(ws / fetch.COUNT_FILE, '{"date":"2026-12-06","count":50}')

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(1, 0, [])
    assert (ws / fetch.COUNT_FILE).read_text(encoding="utf-8") == '{"date":"2026-12-07","count":1}'


def test_adzuna_malformed_counter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)
    ws_mod.atomic_write(ws / fetch.COUNT_FILE, "nope")

    with pytest.raises(NetError):
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    assert fake.urls == []


def test_tc74_count_written_before_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-74 the daily counter is written before the request, so a failure still counts."""
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    ws = make_ws(tmp_path)
    seen: list[int] = []

    def on_call(url: str) -> None:
        seen.append(json.loads((ws / fetch.COUNT_FILE).read_text(encoding="utf-8"))["count"])

    fake = FakeFetch({ADZUNA_PATH: NetError("HTTP 500")}, on_call=on_call)
    monkeypatch.setattr(fetch.net, "fetch", fake)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(0, 0, ["adzuna: HTTP 500"])
    assert seen == [1]
    assert commands.cmd_fetch(ws, "adzuna", "data", "Berlin", "de") == 3


def test_adzuna_key_not_leaked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "ZZKEYZZ1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "ZZKEYZZ2")
    fake = FakeFetch({ADZUNA_PATH: NetError("HTTP 500")})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert commands.cmd_fetch(ws, "adzuna", "data", "Berlin", "de") == 3
    captured = capsys.readouterr()
    result = fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    blobs = [captured.out, captured.err, " ".join(result.failed)]
    blobs.extend(path.read_text(encoding="utf-8", errors="replace") for path in ws.rglob("*") if path.is_file())
    for blob in blobs:
        assert "ZZKEYZZ1" not in blob
        assert "ZZKEYZZ2" not in blob


def test_adzuna_url_query(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result(1))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    fetch.fetch_adzuna(ws, "de", "data engineer", "Berlin")

    parts = urllib.parse.urlsplit(fake.urls[0])
    assert parts.path == ADZUNA_PATH
    query = urllib.parse.parse_qs(parts.query)
    assert query["what"] == ["data engineer"]
    assert query["where"] == ["Berlin"]
    assert query["app_id"] == ["id1"]
    assert query["app_key"] == ["key1"]


def test_adzuna_missing_company(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    result = {"id": "x1", "title": "No company"}
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(result)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(1, 0, [])
    assert [path.name for path in saved_files(ws)] == ["adzuna-unknown-x1.md"]


@pytest.mark.parametrize(
    "body",
    [{"results": [{"title": "x"}]}, {"results": 5}],
    ids=["missing-id", "results-not-a-list"],
)
def test_adzuna_unexpected_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: dict[str, object]
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({ADZUNA_PATH: json.dumps(body).encode()})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(0, 0, ["adzuna: unexpected response"])
    assert saved_files(ws) == []


def test_parse_front_matter() -> None:
    assert fetch.parse_front_matter("title: X\n") is None
    assert fetch.parse_front_matter("---\ntitle: X\n") is None
    assert fetch.parse_front_matter("---\nkey:\n---\n") == {"key": ""}
    assert fetch.parse_front_matter("﻿---\nkey: v\n---\n") == {"key": "v"}
    crlf = fetch.parse_front_matter("---\r\ntitle: A B\r\nurl: https://x\r\n---\r\n")
    assert crlf == {"title": "A B", "url": "https://x"}
    assert crlf is not None and all("\r" not in key and "\r" not in value for key, value in crlf.items())
    assert fetch.parse_front_matter("---\ntitle: X\nignored line\n---\n") == {"title": "X"}


@pytest.mark.parametrize("key", ["vendor", "company", "job_id"])
def test_empty_required_front_value_refetched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(*TWO_JOBS)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))
    fetch.fetch_ats(ws)
    path = saved_files(ws)[0]
    text = path.read_text(encoding="utf-8")
    front = fetch.parse_front_matter(text)
    assert front is not None
    ws_mod.atomic_write(path, text.replace(f"{key}: {front[key]}\n", f"{key}: \n"))

    result = fetch.fetch_ats(ws)

    assert (result.saved, result.skipped) == (1, 1)
    refreshed = front_of(path)
    assert refreshed is not None and refreshed[key]


def test_vendor_missing_optional_description(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lever = json.dumps([{"id": 11, "text": "Lever Job", "hostedUrl": "https://lever.example/11"}]).encode()
    ashby = json.dumps(
        {"jobs": [{"id": 21, "title": "Ashby Job", "jobUrl": "https://ashby.example/21"}]}
    ).encode()
    fake = FakeFetch({"/v0/postings/lever-token": lever, "/posting-api/job-board/ashby-token": ashby})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Lever Co", "lever", "lever-token"), ("Ashby Co", "ashby", "ashby-token"))

    assert fetch.fetch_ats(ws) == fetch.Result(2, 0, [])

    titles = {path.name: (front_of(path) or {}).get("title") for path in saved_files(ws)}
    assert titles == {"lever-lever-co-11.md": "Lever Job", "ashby-ashby-co-21.md": "Ashby Job"}


def test_front_matter_carriage_return_flattened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = (1, "A\rB", "https://boards.example/1", "Body")
    fake = FakeFetch({GREENHOUSE_PATH: greenhouse_body(job)})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path, ("Acme", "greenhouse", "acme"))

    fetch.fetch_ats(ws)

    text = saved_files(ws)[0].read_text(encoding="utf-8")
    assert "title: A B\n" in text
    assert "\r" not in text


def test_adzuna_fetch_base_trailing_slash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:9/")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result(1))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    fetch.fetch_adzuna(ws, "de", "data", "Berlin")

    assert fake.urls[0].startswith("http://127.0.0.1:9/v1/api/jobs/de/search/1?")


def test_adzuna_counter_bool_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)
    ws_mod.atomic_write(ws / fetch.COUNT_FILE, '{"date":"2026-12-07","count":true}')

    with pytest.raises(NetError):
        fetch.fetch_adzuna(ws, "de", "data", "Berlin")
    assert fake.urls == []


def test_adzuna_null_company_uses_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    fake = FakeFetch({ADZUNA_PATH: adzuna_body(adzuna_result("x1", company=None))})
    monkeypatch.setattr(fetch.net, "fetch", fake)
    ws = make_ws(tmp_path)

    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(1, 0, [])
    assert [path.name for path in saved_files(ws)] == ["adzuna-unknown-x1.md"]
