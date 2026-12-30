"""Unit tests for T18: the Adzuna country option and neutral examples (guide §5.2)."""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import pytest

from career import UsageError, commands, fetch, hints, net, transitions
from career.__main__ import main

ROOT = Path(__file__).resolve().parents[2]
CODES = "at,au,be,br,ca,ch,de,es,fr,gb,in,it,mx,nl,nz,pl,sg,us,za"


class Recorder:
    """Replace ``career.net.fetch``: store each URL and return an empty results page."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str, timeout: float = 10) -> bytes:
        self.urls.append(url)
        return b'{"results": []}'


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CAREER_FETCH_BASE", "CAREER_ADZUNA_CAP", "CAREER_WORKSPACE", "CAREER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ADZUNA_APP_ID", "id1")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key1")
    monkeypatch.setenv("CAREER_TODAY", "2026-12-07")


@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(net, "fetch", recorder)
    return recorder


@pytest.fixture
def ws(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    workspace = tmp_path / "ws"
    commands.cmd_init(workspace)
    capsys.readouterr()
    return workspace


def test_countries_list() -> None:
    assert ",".join(fetch.COUNTRIES) == CODES


@pytest.mark.parametrize("code", fetch.COUNTRIES)
def test_each_country_in_path(ws: Path, rec: Recorder, code: str) -> None:
    assert fetch.fetch_adzuna(ws, code, "data", "Berlin") == fetch.Result(0, 0, [])
    assert len(rec.urls) == 1
    parts = urllib.parse.urlsplit(rec.urls[0])
    assert parts.path == f"/v1/api/jobs/{code}/search/1"
    query = urllib.parse.parse_qs(parts.query)
    assert "country" not in query


@pytest.mark.parametrize(("value", "code"), [("de", "de"), ("US", "us"), ("Gb", "gb")])
def test_main_passes_country(ws: Path, rec: Recorder, value: str, code: str) -> None:
    assert main([
        "fetch", "adzuna", "--country", value, "--what", "data", "--where", "Berlin", "--workspace", str(ws),
    ]) == 0
    assert len(rec.urls) == 1
    parts = urllib.parse.urlsplit(rec.urls[0])
    assert parts.path == f"/v1/api/jobs/{code}/search/1"
    query = urllib.parse.parse_qs(parts.query)
    assert query["what"] == ["data"]
    assert query["where"] == ["Berlin"]


@pytest.mark.parametrize("value", ["xx", "", " de", "deu", "../us"])
def test_bad_country_exits_2(
    ws: Path, rec: Recorder, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    counter = ws / fetch.COUNT_FILE
    counter.write_text('{"date":"2026-12-07","count":3}', encoding="utf-8")
    before = counter.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main([
            "fetch", "adzuna", "--country", value, "--what", "data", "--where", "Berlin", "--workspace", str(ws),
        ])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert CODES in captured.err
    assert rec.urls == []
    assert counter.read_bytes() == before


@pytest.mark.parametrize("trailing", [[], ["--country"]], ids=["missing", "no-value"])
def test_missing_country_exits_2(
    ws: Path, rec: Recorder, capsys: pytest.CaptureFixture[str], trailing: list[str]
) -> None:
    counter = ws / fetch.COUNT_FILE
    counter.write_text('{"date":"2026-12-07","count":3}', encoding="utf-8")
    before = counter.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main(["fetch", "adzuna", "--what", "data", "--where", "Berlin", "--workspace", str(ws), *trailing])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert CODES in captured.err
    assert rec.urls == []
    assert counter.read_bytes() == before


def test_bad_country_comes_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rec: Recorder
) -> None:
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    missing = tmp_path / "missing"
    with pytest.raises(SystemExit) as exc:
        main([
            "fetch", "adzuna", "--country", "xx", "--what", "data", "--where", "Berlin", "--workspace", str(missing),
        ])
    assert exc.value.code == 2
    assert not missing.exists()
    assert rec.urls == []


def test_missing_keys_still_exit_3(
    ws: Path, monkeypatch: pytest.MonkeyPatch, rec: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    assert main([
        "fetch", "adzuna", "--country", "de", "--what", "data", "--where", "Berlin", "--workspace", str(ws),
    ]) == 3
    err = capsys.readouterr().err
    assert "ADZUNA_APP_ID" in err
    assert "ADZUNA_APP_KEY" in err
    assert rec.urls == []
    assert not (ws / fetch.COUNT_FILE).exists()


def test_counter_shared_by_countries(
    ws: Path, monkeypatch: pytest.MonkeyPatch, rec: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CAREER_ADZUNA_CAP", "2")
    results = [
        main(["fetch", "adzuna", "--country", code, "--what", "data", "--where", "Berlin", "--workspace", str(ws)])
        for code in ("de", "us", "gb")
    ]
    assert results == [0, 0, 3]
    assert len(rec.urls) == 2
    assert "daily cap reached (2)" in capsys.readouterr().err


def test_adzuna_help(rec: Recorder, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["fetch", "adzuna", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert CODES in out
    assert "place, e.g. berlin" in " ".join(out.split())


def test_ats_takes_no_country(rec: Recorder, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["fetch", "ats", "--country", "de"])
    assert exc.value.code == 2
    assert rec.urls == []


def test_offer_examples(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["status", "--help"])
    assert exc.value.code == 0
    assert "EUR 60000" in capsys.readouterr().out

    hints.row_hint("J-1", "INTERVIEW")
    assert "EUR 60000" in capsys.readouterr().err

    with pytest.raises(UsageError) as excinfo:
        transitions.set_status(ws, "j1", "OFFER")
    assert "EUR 60000" in str(excinfo.value)


def test_prompt_asks_for_country() -> None:
    text = (ROOT / "prompts" / "orchestrator.md").read_text(encoding="utf-8")
    assert "ask the user which country" in text
    assert "--country <code>" in text
    assert " ".join(fetch.COUNTRIES) in text


def test_query_unchanged(ws: Path, rec: Recorder) -> None:
    assert fetch.fetch_adzuna(ws, "de", "data engineer", "Berlin") == fetch.Result(0, 0, [])
    parts = urllib.parse.urlsplit(rec.urls[0])
    query = urllib.parse.parse_qs(parts.query)
    assert query == {
        "app_id": ["id1"],
        "app_key": ["key1"],
        "results_per_page": ["50"],
        "what": ["data engineer"],
        "where": ["Berlin"],
        "content-type": ["application/json"],
    }


def test_base_trailing_slash_with_country(
    ws: Path, monkeypatch: pytest.MonkeyPatch, rec: Recorder
) -> None:
    monkeypatch.setenv("CAREER_FETCH_BASE", "http://127.0.0.1:9/")
    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(0, 0, [])
    assert rec.urls[0].startswith("http://127.0.0.1:9/v1/api/jobs/de/search/1?")


@pytest.mark.parametrize("columns", ["20", "80", "200"])
def test_help_codes_at_terminal_widths(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], columns: str
) -> None:
    monkeypatch.setenv("COLUMNS", columns)
    with pytest.raises(SystemExit) as exc:
        main(["fetch", "adzuna", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert CODES in out
    assert "place, e.g. berlin" in " ".join(out.split())

    with pytest.raises(SystemExit) as exc:
        main(["fetch", "adzuna", "--what", "data"])
    assert exc.value.code == 2
    assert CODES in capsys.readouterr().err


def test_counter_increments_across_countries(
    ws: Path, rec: Recorder
) -> None:
    for code in ("de", "us"):
        assert main([
            "fetch", "adzuna", "--country", code, "--what", "data", "--where", "Berlin", "--workspace", str(ws),
        ]) == 0
    data = json.loads((ws / fetch.COUNT_FILE).read_text(encoding="utf-8"))
    assert data == {"date": "2026-12-07", "count": 2}


def test_bad_country_creates_no_counter(
    ws: Path, rec: Recorder
) -> None:
    counter = ws / fetch.COUNT_FILE
    counter.unlink(missing_ok=True)
    with pytest.raises(SystemExit) as exc:
        main([
            "fetch", "adzuna", "--country", "xx", "--what", "data", "--where", "Berlin", "--workspace", str(ws),
        ])
    assert exc.value.code == 2
    assert not counter.exists()


def test_country_absent_from_saved_file(
    ws: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = json.dumps({
        "results": [{
            "id": "1",
            "title": "Data Engineer",
            "redirect_url": "https://example.test/1",
            "description": "Role description",
            "company": {"display_name": "Acme"},
        }]
    }).encode("utf-8")
    monkeypatch.setattr(net, "fetch", lambda url, timeout=10: body)
    assert fetch.fetch_adzuna(ws, "de", "data", "Berlin") == fetch.Result(1, 0, [])
    files = list((ws / "inbox" / "jds").glob("*.md"))
    assert len(files) == 1
    front = fetch.parse_front_matter(files[0].read_text(encoding="utf-8"))
    assert front is not None
    assert set(front) == set(fetch.FRONT_KEYS)
    assert "country" not in front


def test_option_value_cannot_be_another_option(
    ws: Path, rec: Recorder
) -> None:
    counter = ws / fetch.COUNT_FILE
    counter.write_text('{"date":"2026-12-07","count":3}', encoding="utf-8")
    before = counter.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main([
            "fetch", "adzuna", "--country", "--what", "data", "--where", "Berlin", "--workspace", str(ws),
        ])
    assert exc.value.code == 2
    assert rec.urls == []
    assert counter.read_bytes() == before


def test_no_old_examples() -> None:
    old_place = "singa" + "pore"
    old_currency = "sg" + "d"
    files: list[Path] = []
    for folder in ("career", "prompts", "tests/unit"):
        files.extend(
            path for path in sorted((ROOT / folder).rglob("*"))
            if path.is_file() and path.suffix in {".py", ".md", ".txt", ".html"}
        )
    files.append(ROOT / "README.md")
    files = [path for path in files if path.is_file()]
    hits: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            lowered = line.lower()
            if old_place in lowered or old_currency in lowered:
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
    assert len(files) >= 20
    assert not hits, "\n".join(hits)
