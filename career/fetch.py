"""Fetch helpers: ATS slugs, inbox id numbering and vendor fetchers (UC-07, UC-08, UC-09)."""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.parse
from pathlib import Path
from typing import NamedTuple

from career import NetError, checks, clock, net
from career import ws as ws_mod

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_TAG_RE = re.compile(r"<[^>]+>")


class Result(NamedTuple):
    """The outcome of one fetch run."""

    saved: int
    skipped: int
    failed: list[str]
    filtered: int = 0


PAUSE: float = 1.0
FRONT_KEYS: tuple[str, ...] = ("source", "vendor", "company", "job_id", "title", "url")
VENDORS: dict[str, tuple[str, str]] = {
    "greenhouse": ("https://boards-api.greenhouse.io", "/v1/boards/{token}/jobs?content=true"),
    "lever": ("https://api.lever.co", "/v0/postings/{token}?mode=json"),
    "ashby": ("https://api.ashbyhq.com", "/posting-api/job-board/{token}"),
}
ADZUNA_BASE = "https://api.adzuna.com"
COUNTRIES: tuple[str, ...] = (
    "at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "gb", "in", "it", "mx", "nl", "nz", "pl", "sg", "us", "za",
)
ADZUNA_PATH = "/v1/api/jobs/{country}/search/1"
ADZUNA_DEFAULT_CAP = 50
COUNT_FILE = ".adzuna_count"


def slug(s: str) -> str:
    """Lower-case ``s``; each run outside ``[a-z0-9]`` becomes ``-``; trim ``-``."""
    return _NON_ALNUM_RE.sub("-", s.lower()).strip("-")


def assign_ids(paths: list[Path]) -> list[str]:
    """Assign UC-09 ids: sorted by name, first free ``slug`` then ``slug-2``, ``slug-3``, …."""
    taken: set[str] = set()
    result: list[str] = []
    for path in sorted(paths, key=lambda item: item.name):
        base = slug(path.stem)
        ident = base
        suffix = 2
        while ident in taken:
            ident = f"{base}-{suffix}"
            suffix += 1
        taken.add(ident)
        result.append(ident)
    return result


def parse_front_matter(text: str) -> dict[str, str] | None:
    """Parse a leading ``---`` block; return ``None`` when it is missing or unclosed."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0] != "---":
        return None
    result: dict[str, str] = {}
    for line in lines[1:]:
        if line == "---":
            return result
        if ": " in line:
            key, value = line.split(": ", 1)
            result[key.strip()] = value.strip()
        elif line.strip().endswith(":"):
            result[line.strip()[:-1].strip()] = ""
    return None


def _flatten(value: object) -> str:
    """Make one front-matter value fit on a single line."""
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def _render(source: str, vendor: str, company: str, job_id: str, title: str, url: str, body: str) -> str:
    """Render one posting as front-matter Markdown."""
    values = {
        "source": source,
        "vendor": vendor,
        "company": company,
        "job_id": job_id,
        "title": title,
        "url": url,
    }
    lines = ["---"]
    lines.extend(f"{key}: {_flatten(values[key])}" for key in FRONT_KEYS)
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body + "\n"


def _posting_path(ws: Path, vendor: str, company: str, job_id: str, unknown: bool = False) -> Path:
    """Return the inbox path for one posting."""
    company_slug = slug(company)
    if unknown and not company_slug:
        company_slug = "unknown"
    return ws / "inbox" / "jds" / f"{vendor}-{company_slug}-{slug(job_id)}.md"


def _saved_keys(ws: Path) -> set[tuple[str, str, str]]:
    """Return ``(vendor, company, job_id)`` for every complete saved posting."""
    keys: set[tuple[str, str, str]] = set()
    folder = ws / "inbox" / "jds"
    if not folder.is_dir():
        return keys
    for path in folder.iterdir():
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        front = parse_front_matter(text)
        if front is None:
            continue
        if not all(key in front for key in FRONT_KEYS):
            continue
        if not front["vendor"] or not front["company"] or not front["job_id"]:
            continue
        keys.add((front["vendor"], front["company"], front["job_id"]))
    return keys


def _extract_with_locations(vendor: str, data: object) -> list[tuple[str, str, str, str, list[str]]]:
    """Return ``(job_id, title, url, text, locations)`` for each posting (UC-07 Filters)."""
    if vendor == "greenhouse":
        postings = []
        for job in data["jobs"]:  # type: ignore[index]
            content = html.unescape(job["content"])
            location = job.get("location") or {}
            postings.append((str(job["id"]), job["title"], job["absolute_url"], _TAG_RE.sub(" ", content),
                             [location.get("name") or ""]))
        return postings
    if vendor == "lever":
        postings = []
        for posting in data:  # type: ignore[union-attr]
            categories = posting.get("categories") or {}
            locations = [categories.get("location") or ""] + list(categories.get("allLocations") or [])
            postings.append((str(posting["id"]), posting["text"], posting["hostedUrl"],
                             posting.get("descriptionPlain", ""), locations))
        return postings
    postings = []
    for job in data["jobs"]:  # type: ignore[index]
        locations = [job.get("location") or ""]
        locations += [(entry or {}).get("location") or "" for entry in job.get("secondaryLocations") or []]
        postings.append((str(job["id"]), job["title"], job["jobUrl"], job.get("descriptionPlain", ""), locations))
    return postings


def _matches(title: str, locations: list[str], where: list[str], what: list[str]) -> bool:
    """True when the posting passes the ``--where`` and ``--what`` filters (case-insensitive substrings)."""
    if where and not any(w.lower() in str(loc).lower() for w in where for loc in locations if loc):
        return False
    return not what or any(w.lower() in str(title).lower() for w in what)


def _save(ws: Path, saved_keys: set[tuple[str, str, str]], vendor: str, source: str, company: str,
          postings: list[tuple[str, str, str, str]], unknown: bool = False) -> tuple[int, int]:
    """Save each unseen posting; return ``(saved, skipped)``."""
    saved = 0
    skipped = 0
    for job_id, title, url, text in postings:
        key = (vendor, company, job_id)
        if key in saved_keys:
            skipped += 1
            continue
        ws_mod.atomic_write(_posting_path(ws, vendor, company, job_id, unknown),
                            _render(source, vendor, company, job_id, title, url, text))
        saved_keys.add(key)
        saved += 1
    return saved, skipped


def fetch_ats(ws: Path, where: list[str] | None = None, what: list[str] | None = None) -> Result:
    """Fetch the target companies' ATS boards and save new postings that pass the filters (UC-07)."""
    where = where or []
    what = what or []
    text = ws_mod.strip_comments((ws / checks.RESEARCH_FILE).read_text(encoding="utf-8", errors="replace"))
    targets = [target for target in checks.parse_targets(text) if target.vendor]
    if not targets:
        return Result(0, 0, [])
    saved_keys = _saved_keys(ws)
    base_env = os.environ.get("CAREER_FETCH_BASE")
    saved = 0
    skipped = 0
    filtered = 0
    failed: list[str] = []
    for index, target in enumerate(targets):
        if index:
            time.sleep(PAUSE)
        try:
            base = base_env or VENDORS[target.vendor][0]
            path = VENDORS[target.vendor][1].format(token=urllib.parse.quote(target.token, safe=""))
            body = net.fetch(base.rstrip("/") + path)
            data = json.loads(body)
            found = _extract_with_locations(target.vendor, data)
        except NetError as exc:
            failed.append(f"{target.company}: {exc}")
            continue
        except ValueError:
            failed.append(f"{target.company}: bad JSON")
            continue
        except (KeyError, TypeError, AttributeError):
            failed.append(f"{target.company}: unexpected response")
            continue
        postings = [(job_id, title, url, text) for job_id, title, url, text, locations in found
                    if _matches(title, locations, where, what)]
        filtered += len(found) - len(postings)
        target_saved, target_skipped = _save(
            ws, saved_keys, target.vendor, "ats", target.company, postings
        )
        saved += target_saved
        skipped += target_skipped
    return Result(saved, skipped, failed, filtered)


def _read_counter(path: Path) -> int:
    """Return today's count from ``.adzuna_count``; a missing file means 0."""
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
        date_value = data["date"]
        count_value = data["count"]
        if not isinstance(date_value, str) or not isinstance(count_value, int) or isinstance(count_value, bool):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise NetError(".adzuna_count is malformed; delete it to reset") from None
    if date_value != clock.today().isoformat():
        return 0
    return count_value


def fetch_adzuna(ws: Path, country: str, what: str, where: str) -> Result:
    """Fetch one Adzuna results page under a daily cap (UC-08)."""
    app_id = os.environ.get("ADZUNA_APP_ID", "")
    app_key = os.environ.get("ADZUNA_APP_KEY", "")
    if not app_id or not app_key:
        raise NetError("ADZUNA_APP_ID and ADZUNA_APP_KEY must be set")

    cap_text = os.environ.get("CAREER_ADZUNA_CAP")
    if cap_text is None:
        cap = ADZUNA_DEFAULT_CAP
    else:
        try:
            cap = int(cap_text)
        except ValueError:
            raise NetError("CAREER_ADZUNA_CAP must be a non-negative integer") from None
        if cap < 0:
            raise NetError("CAREER_ADZUNA_CAP must be a non-negative integer")

    counter_path = ws / COUNT_FILE
    count = _read_counter(counter_path)
    if count >= cap:
        raise NetError(f"daily cap reached ({cap})")
    ws_mod.atomic_write(
        counter_path,
        json.dumps({"date": clock.today().isoformat(), "count": count + 1}, separators=(",", ":")),
    )

    base = os.environ.get("CAREER_FETCH_BASE") or ADZUNA_BASE
    query = urllib.parse.urlencode(
        {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 50,
            "what": what,
            "where": where,
            "content-type": "application/json",
        }
    )
    try:
        data = json.loads(net.fetch(base.rstrip("/") + ADZUNA_PATH.format(country=country) + "?" + query))
        postings = [
            (
                str(result["id"]),
                result.get("title", ""),
                result.get("redirect_url", ""),
                result.get("description", ""),
                (result.get("company") or {}).get("display_name", ""),
            )
            for result in data["results"]  # type: ignore[index]
        ]
    except NetError as exc:
        return Result(0, 0, [f"adzuna: {exc}"])
    except ValueError:
        return Result(0, 0, ["adzuna: bad JSON"])
    except (KeyError, TypeError, AttributeError):
        return Result(0, 0, ["adzuna: unexpected response"])

    saved_keys = _saved_keys(ws)
    saved = 0
    skipped = 0
    for job_id, title, url, text, company in postings:
        key = ("adzuna", company, job_id)
        if key in saved_keys:
            skipped += 1
            continue
        ws_mod.atomic_write(
            _posting_path(ws, "adzuna", company, job_id, unknown=True),
            _render("adzuna", "adzuna", company, job_id, title, url, text),
        )
        saved_keys.add(key)
        saved += 1
    return Result(saved, skipped, [])
