"""Workspace content checks (UC-03, UC-04, UC-05, UC-10, UC-15, UC-16, UC-17)."""

from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import NamedTuple

from career import csvdb, gatelog, pii
from career import ws as ws_mod

STATE_FILE = "01_state_and_roadmap.md"
RESEARCH_FILE = "02_market_research.md"
EVIDENCE_FILE = "04_master_evidence.md"
PREP_FILE = "05_interview_prep.md"
FEEDBACK_FILE = "06_feedback_log.md"

EVIDENCE_RE = re.compile(r"^- (E-\d{3,}) \[(public|confidential(?:: [^\]]+)?)\] (.+)$")
STORY_ID_RE = re.compile(r"\[(E-\d{3,})\]")
SCORE_RE = re.compile(r"Score: \d+/5")
NA_REASON_RE = re.compile(r"^n/a: \S")
LAST_REFRESHED_RE = re.compile(r"^Last refreshed: (\d{4}-\d{2}-\d{2})\s*$")
URL_RE = re.compile(r"https?://\S+")
TABLE_SEPARATOR_RE = re.compile(r":?-+:?")

BASELINE_HEADINGS: tuple[str, ...] = (
    "Skills",
    "Values",
    "Work style",
    "Constraints",
    "Current compensation",
    "Target compensation",
    "Market comparison",
    "Skill gaps",
    "SWOT",
)
ROADMAP_HEADINGS: tuple[str, ...] = (
    "Trajectory",
    "90-day plan",
    "1-2 year plan",
    "Upskilling",
    "Portfolio",
)
TRAJECTORIES: tuple[str, ...] = ("Linear Progression", "Adjacent Pivot", "Strategic Leap")
VENDORS: tuple[str, ...] = ("greenhouse", "lever", "ashby")
RESEARCH_SECTIONS: tuple[str, ...] = (
    "Role benchmarks",
    "Skill demand",
    "Compensation benchmarks",
    "Company dossiers",
    "Target companies",
)
MAX_RESEARCH_AGE_DAYS = 30
SCORE_PAIRS: tuple[tuple[str, str], ...] = (
    ("skill_match", "skill_reason"),
    ("scope_alignment", "scope_reason"),
    ("compensation", "compensation_reason"),
    ("growth", "growth_reason"),
)
VALID_SCORES = frozenset({"1", "2", "3", "4", "5", "n/a"})
GATE_EVENTS: dict[str, str] = {"APPROVED": "approve", "VERIFIED": "verify", "APPLIED": "applied"}
OFFER_HEADINGS: tuple[str, ...] = (
    "Versus baseline",
    "Versus benchmarks",
    "Talking points",
    "Counter-offer",
    "Likely pushback",
)
STORY_PREFIX = "Story: "
COMPENSATION_SUFFIX = " must be a range <CUR> <low>-<high>"

DRAFT_FILES: tuple[str, ...] = ("resume.md", "pitch.md", "outreach.md")
REQUIRED_DRAFT_FILES: tuple[str, ...] = ("resume.md", "pitch.md")
SLOP_WORDS: tuple[str, ...] = ("delve", "spearheaded", "testament", "passionate")
SLOP_FILE: Path = Path(__file__).with_name("slop_words.txt")
CHANGES_HEADING = "## Changes for review"

_DRAFT_TOKEN_RE = re.compile(r"\[E-\d{3,}\]")
_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
_TAG_RE = re.compile(r"<[A-Za-z/!][^>]*>")


class Evidence(NamedTuple):
    id: str
    tag: str
    terms: tuple[str, ...]
    text: str
    line: int


class Target(NamedTuple):
    company: str
    vendor: str
    token: str


def _read(ws: Path, name: str) -> str:
    """Read one workspace file as UTF-8 and remove HTML comments, keeping line numbers."""
    return ws_mod.strip_comments((ws / name).read_text(encoding="utf-8", errors="replace"))


def _merge(own: list[str], other: list[str]) -> list[str]:
    """Concatenate, keeping the first occurrence of each exact error."""
    return list(dict.fromkeys(own + other))


def parse_evidence(text: str) -> dict[str, Evidence]:
    """Map evidence ID to its bullet; only valid bullets count, first wins."""
    text = ws_mod.strip_comments(text)
    result: dict[str, Evidence] = {}
    for index, line in enumerate(text.split("\n"), 1):
        match = EVIDENCE_RE.match(line)
        if match is None:
            continue
        ident = match.group(1)
        raw_tag = match.group(2)
        if raw_tag == "public":
            tag, terms = "public", ()
        else:
            tag = "confidential"
            if raw_tag.startswith("confidential: "):
                terms = tuple(part.strip() for part in raw_tag[len("confidential: "):].split(" | "))
            else:
                terms = ()
        if ident not in result:
            result[ident] = Evidence(ident, tag, terms, match.group(3), index)
    return result


def check_pii(ws: Path) -> list[str]:
    """Report PII in every Markdown/text/CSV file and a bad current compensation.

    Job postings under ``inbox/jds/`` are not errors here: recruiter contact
    details are normal in a posting. They are reported by :func:`check_pii_warnings`.
    """
    return _pii_errors(ws, with_jobs=False)


def check_pii_warnings(ws: Path) -> list[str]:
    """Report PII in job postings under ``inbox/jds/`` as ``warning`` lines."""
    return [
        f"warning {rel}:{line}: pii {name}"
        for rel, line, name in _pii_hits(ws, with_jobs=True)
    ]


def _pii_errors(ws: Path, with_jobs: bool) -> list[str]:
    if with_jobs:
        return [f"{rel}:{line}: pii {name}" for rel, line, name in _pii_hits(ws, True)]
    return [f"{rel}:{line}: pii {name}" for rel, line, name in _pii_hits(ws, False)] + [
        f"{rel}:{line}: {rule}{COMPENSATION_SUFFIX}"
        for rel, line, rule in _compensation_hits(ws)
    ]


def _compensation_hits(ws: Path) -> list[tuple[str, int, str]]:
    state = ws / STATE_FILE
    if not state.is_file():
        return []
    text = ws_mod.strip_comments(state.read_text(encoding="utf-8", errors="replace"))
    return [(STATE_FILE, line, rule) for line, rule in pii.check_compensation(text)]


def _pii_hits(ws: Path, with_jobs: bool) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for path in sorted(ws.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".md", ".txt", ".csv"):
            continue
        rel = path.relative_to(ws).as_posix()
        if not with_jobs and rel.startswith("inbox/jds/"):
            continue
        if with_jobs and not rel.startswith("inbox/jds/"):
            continue
        text = ws_mod.strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        for line, name in pii.scan(text):
            hits.append((rel, line, name))
    return hits


def check_evidence(ws: Path) -> list[str]:
    """Report malformed or duplicate evidence bullets."""
    errors: list[str] = []
    seen: dict[str, int] = {}
    for index, line in enumerate(_read(ws, EVIDENCE_FILE).split("\n"), 1):
        if not line.startswith("- E"):
            continue
        match = EVIDENCE_RE.match(line)
        if match is None:
            errors.append(f"{EVIDENCE_FILE}:{index}: bad evidence bullet")
            continue
        ident = match.group(1)
        if ident in seen:
            errors.append(f"{EVIDENCE_FILE}:{index}: duplicate {ident} (first at line {seen[ident]})")
        else:
            seen[ident] = index
    return _merge(errors, check_pii(ws))


def check_state(ws: Path) -> list[str]:
    """Report missing/empty UC-05 headings and invalid state values."""
    errors: list[str] = []
    text = _read(ws, STATE_FILE)
    top = ws_mod.sections(text, 2)
    for section_name, required in (("Baseline", BASELINE_HEADINGS), ("Roadmap", ROADMAP_HEADINGS)):
        if section_name not in top:
            for name in required:
                errors.append(f"{STATE_FILE}:1: missing ### {name}")
            continue
        section_line, body = top[section_name]
        subs = ws_mod.sections(body, 3)
        for name in required:
            if name not in subs:
                errors.append(f"{STATE_FILE}:{section_line}: missing ### {name}")
                continue
            rel_line, sub_body = subs[name]
            heading_line = section_line + rel_line
            stripped = sub_body.strip()
            if not stripped:
                errors.append(f"{STATE_FILE}:{heading_line}: empty ### {name}")
                continue
            if name == "Trajectory" and stripped not in TRAJECTORIES:
                errors.append(
                    f"{STATE_FILE}:{heading_line}: ### Trajectory must be one of "
                    "Linear Progression, Adjacent Pivot, Strategic Leap"
                )
            if name == "Target compensation" and not pii.RANGE_RE.fullmatch(stripped):
                errors.append(
                    f"{STATE_FILE}:{heading_line}: ### Target compensation must be a range <CUR> <low>-<high>"
                )
    for line, rule in pii.check_compensation(text):
        errors.append(f"{STATE_FILE}:{line}: {rule}{COMPENSATION_SUFFIX}")
    return _merge(errors, check_pii(ws))


def check_opportunities(ws: Path) -> list[str]:
    """Report invalid scores/reasons and missing gate events for each CSV row."""
    errors: list[str] = []
    for index, row in enumerate(csvdb.read_rows(ws)):
        line = index + 2
        status = row["status"]
        if status not in ("NEW", "WITHDRAWN"):
            for score_key, reason_key in SCORE_PAIRS:
                score = row[score_key]
                reason = row[reason_key]
                if score == "":
                    errors.append(f"{csvdb.FILE}:{line}: {score_key} empty")
                elif score not in VALID_SCORES:
                    errors.append(f"{csvdb.FILE}:{line}: {score_key} must be 1-5 or n/a")
                if reason.strip() == "":
                    errors.append(f"{csvdb.FILE}:{line}: {reason_key} empty")
                elif score == "n/a" and not NA_REASON_RE.match(reason):
                    errors.append(f'{csvdb.FILE}:{line}: {reason_key} must start "n/a: "')
        event = GATE_EVENTS.get(status)
        if event is not None and not gatelog.has(ws, row["id"], event):
            errors.append(f"{csvdb.FILE}:{line}: missing gate event {event} for {row['id']}")
    return _merge(errors, check_pii(ws))


def check_prep(ws: Path) -> list[str]:
    """Report incomplete dossiers and stories for INTERVIEW rows."""
    errors: list[str] = []
    text = _read(ws, PREP_FILE)
    evidence = parse_evidence(_read(ws, EVIDENCE_FILE))
    top = ws_mod.sections(text, 2)
    for row in csvdb.read_rows(ws):
        if row["status"] != "INTERVIEW":
            continue
        ident = row["id"]
        dossier = top.get(f"Dossier {ident}")
        if dossier is None:
            errors.append(f"{PREP_FILE}:1: missing ## Dossier {ident}")
            continue
        section_line, body = dossier
        subs = ws_mod.sections(body, 3)
        for name in ("Likely loop", "Company challenges", "Questions", "Drill: Behavioral", "Rubric"):
            if name not in subs:
                errors.append(f"{PREP_FILE}:{section_line}: missing ### {name}")
        if "Drill: Technical" not in subs and "Drill: Case study" not in subs:
            errors.append(f"{PREP_FILE}:{section_line}: missing ### Drill: Technical or Drill: Case study")
        for name, (rel_line, drill_body) in subs.items():
            if not name.startswith("Drill: "):
                continue
            if not any(SCORE_RE.fullmatch(line.strip()) for line in drill_body.split("\n")):
                errors.append(f"{PREP_FILE}:{section_line + rel_line}: ### {name} has no Score: n/5")
        for name, (rel_line, story_body) in subs.items():
            if not name.startswith(STORY_PREFIX):
                continue
            story_line = section_line + rel_line
            ids = list(dict.fromkeys(STORY_ID_RE.findall(story_body)))
            if not ids:
                errors.append(f"{PREP_FILE}:{story_line}: story cites no evidence ID")
            for evidence_id in ids:
                if evidence_id not in evidence:
                    errors.append(f"{PREP_FILE}:{story_line}: story cites unknown {evidence_id}")
    return _merge(errors, check_pii(ws))


def check_offer(ws: Path) -> list[str]:
    """Report incomplete offer sections and a counter-offer without a range."""
    errors: list[str] = []
    text = _read(ws, PREP_FILE)
    top = ws_mod.sections(text, 2)
    for row in csvdb.read_rows(ws):
        if row["status"] != "OFFER":
            continue
        ident = row["id"]
        offer = top.get(f"Offer {ident}")
        if offer is None:
            errors.append(f"{PREP_FILE}:1: missing ## Offer {ident}")
            continue
        section_line, body = offer
        subs = ws_mod.sections(body, 3)
        for name in OFFER_HEADINGS:
            if name not in subs:
                errors.append(f"{PREP_FILE}:{section_line}: missing ### {name}")
        if "Counter-offer" in subs:
            rel_line, counter_body = subs["Counter-offer"]
            if pii.RANGE_RE.search(counter_body) is None:
                errors.append(
                    f"{PREP_FILE}:{section_line + rel_line}: ### Counter-offer needs a range <CUR> <low>-<high>"
                )
    return _merge(errors, check_pii(ws))


def check_feedback(ws: Path) -> list[str]:
    """Report gap lines without an arrow or naming an unknown workspace file."""
    errors: list[str] = []
    for index, line in enumerate(_read(ws, FEEDBACK_FILE).split("\n"), 1):
        stripped = line.strip()
        if not stripped.startswith("- gap:"):
            continue
        if " -> " not in stripped:
            errors.append(f'{FEEDBACK_FILE}:{index}: gap line needs "-> <file>"')
            continue
        target = stripped.rsplit(" -> ", 1)[1].strip()
        if target not in ws_mod.FILES:
            errors.append(f"{FEEDBACK_FILE}:{index}: gap names unknown file {target}")
    return _merge(errors, check_pii(ws))


def _cells(line: str) -> list[str]:
    """Split one Markdown table line into stripped cells."""
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(TABLE_SEPARATOR_RE.fullmatch(cell) for cell in cells)


def _target_rows(text: str) -> list[tuple[int, list[str]]]:
    """Return (file line number, cells) for each row under ``## Target companies``."""
    section = ws_mod.sections(ws_mod.strip_comments(text), 2).get("Target companies")
    if section is None:
        return []
    section_line, body = section
    result: list[tuple[int, list[str]]] = []
    for offset, line in enumerate(body.split("\n")):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = _cells(stripped)
        if [cell.lower() for cell in cells] == ["company", "vendor", "token"]:
            continue
        if _is_separator(cells):
            continue
        result.append((section_line + 1 + offset, cells))
    return result


def parse_targets(text: str) -> list[Target]:
    """Return a ``Target`` for each three-cell row under ``## Target companies``."""
    return [Target(cells[0], cells[1], cells[2]) for _, cells in _target_rows(text) if len(cells) == 3]


def research_date_errors(text: str, today: datetime.date) -> list[str]:
    """Report a missing, malformed or stale ``Last refreshed`` line (UC-06)."""
    for index, line in enumerate(text.split("\n"), 1):
        match = LAST_REFRESHED_RE.match(line)
        if match is None:
            continue
        try:
            refreshed = datetime.date.fromisoformat(match.group(1))
        except ValueError:
            return [f"{RESEARCH_FILE}:{index}: bad Last refreshed date"]
        if (today - refreshed).days > MAX_RESEARCH_AGE_DAYS:
            return [f"{RESEARCH_FILE}:{index}: Last refreshed older than 30 days"]
        return []
    return [f"{RESEARCH_FILE}:1: missing Last refreshed: YYYY-MM-DD"]


def target_errors(text: str) -> list[str]:
    """Report an invalid ``## Target companies`` table, in file order."""
    if "Target companies" not in ws_mod.sections(ws_mod.strip_comments(text), 2):
        return [f"{RESEARCH_FILE}:1: missing ## Target companies"]
    errors: list[str] = []
    seen: set[str] = set()
    for line, cells in _target_rows(text):
        if len(cells) != 3:
            errors.append(f"{RESEARCH_FILE}:{line}: target row needs | company | vendor | token |")
            continue
        company, vendor, token = cells
        if company == "":
            errors.append(f"{RESEARCH_FILE}:{line}: target row has no company")
        if vendor != "" and vendor not in VENDORS:
            errors.append(f"{RESEARCH_FILE}:{line}: unknown vendor {vendor}")
        if vendor in VENDORS and token == "":
            errors.append(f"{RESEARCH_FILE}:{line}: vendor {vendor} has no token")
        if company and company in seen:
            errors.append(f"{RESEARCH_FILE}:{line}: duplicate company {company}")
        if company:
            seen.add(company)
    return errors


def check_research(ws: Path, today: datetime.date) -> list[str]:
    """Report UC-06 errors in ``02_market_research.md``."""
    text = _read(ws, RESEARCH_FILE)
    errors = research_date_errors(text, today)
    sections = ws_mod.sections(text, 2)
    for name in RESEARCH_SECTIONS:
        if name not in sections:
            errors.append(f"{RESEARCH_FILE}:1: missing ## {name}")
    compensation = sections.get("Compensation benchmarks")
    if compensation is not None:
        section_line, body = compensation
        for offset, line in enumerate(body.split("\n")):
            if not line.lstrip().startswith("- "):
                continue
            line_number = section_line + 1 + offset
            if pii.RANGE_RE.search(line) is None:
                errors.append(
                    f"{RESEARCH_FILE}:{line_number}: compensation bullet needs a range <CUR> <low>-<high>"
                )
            if URL_RE.search(line) is None:
                errors.append(f"{RESEARCH_FILE}:{line_number}: compensation bullet needs an http(s) URL")
    errors.extend(target_errors(text))
    return _merge(errors, check_pii(ws))


def numbers(text: str) -> list[str]:
    """Return the UC-13 number tokens of ``text``, with commas and ``%`` removed."""
    result: list[str] = []
    for token in _NUMBER_RE.findall(text):
        value = token.replace(",", "").replace("%", "")
        if value:
            result.append(value)
    return result


def slop_words() -> tuple[str, ...]:
    """Return the built-in slop words plus one per non-blank line of ``SLOP_FILE``."""
    extra = [
        line.strip()
        for line in SLOP_FILE.read_text(encoding="utf-8", errors="replace").split("\n")
        if line.strip()
    ]
    return tuple(SLOP_WORDS) + tuple(extra)


def draft_missing(ws: Path, id: str) -> list[str]:
    """Return ``<file>: missing`` for each absent required draft file."""
    folder = ws / "outputs" / id
    return [f"{name}: missing" for name in REQUIRED_DRAFT_FILES if not (folder / name).is_file()]


def _term_pattern(term: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def _word_pattern(word: str) -> re.Pattern[str]:
    return re.compile(r"\b" + re.escape(word) + r"\b", re.IGNORECASE)


def _changes_flags(lines: list[str]) -> list[bool]:
    """Return, per line, whether it is inside the ``## Changes for review`` section."""
    flags: list[bool] = []
    in_changes = False
    for line in lines:
        stripped = line.strip()
        if stripped == CHANGES_HEADING:
            in_changes = True
        elif stripped.startswith("# ") or stripped.startswith("## "):
            in_changes = False
        flags.append(in_changes)
    return flags


def _draft_file_errors(name: str, lines: list[str], evidence: dict[str, Evidence]) -> list[str]:
    """Run checks 1-6 on one draft file, in line then check-number order."""
    errors: list[str] = []
    flags = _changes_flags(lines)
    changes = {lines[index].strip() for index, flag in enumerate(flags) if flag}
    terms = [
        _term_pattern(term)
        for item in evidence.values()
        if item.tag == "confidential"
        for term in item.terms
        if term
    ]
    slops = [_word_pattern(word) for word in slop_words() if word]
    pii_lines = {line for line, _ in pii.scan("\n".join(lines))} if name == "resume.md" else set()
    for index, line in enumerate(lines, 1):
        stripped = line.strip()
        found: set[int] = set()
        if name == "resume.md":
            if index == 1 and line != pii.PLACEHOLDER:
                found.add(4)
            if index in pii_lines:
                found.add(4)
        if name == "resume.md" and line.startswith("- ") and not flags[index - 1]:
            tokens = _DRAFT_TOKEN_RE.findall(line)
            token_ok = len(tokens) == 1 and line.rstrip().endswith(tokens[0]) and tokens[0][1:-1] in evidence
            if not token_ok:
                found.add(1)
            else:
                ident = tokens[0][1:-1]
                cited = evidence[ident]
                rest = line.rstrip()[: -len(tokens[0])][len("- "):]
                normalised = cited.text.replace(",", "").replace("%", "")
                if any(value not in normalised for value in numbers(rest)):
                    found.add(2)
                if cited.tag == "confidential" and f"- [{ident}] generalised" not in changes:
                    found.add(3)
        if any(pattern.search(line) for pattern in terms):
            found.add(3)
        if any(pattern.search(line) for pattern in slops):
            found.add(5)
        if stripped.startswith("|") or _TAG_RE.search(line) or "![" in line:
            found.add(6)
        for check_number in sorted(found):
            errors.append(f"{name}:{index}: check {check_number}")
    return errors


def check_draft(ws: Path, id: str) -> list[str]:
    """Run the six UC-13 draft checks for one row and merge ``check_pii``."""
    missing = draft_missing(ws, id)
    if missing:
        return _merge(missing, check_pii(ws))
    evidence = parse_evidence(_read(ws, EVIDENCE_FILE))
    errors: list[str] = []
    folder = ws / "outputs" / id
    for name in DRAFT_FILES:
        path = folder / name
        if not path.is_file():
            continue
        text = ws_mod.strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        lines = [line.rstrip("\r") for line in text.split("\n")]
        errors.extend(_draft_file_errors(name, lines, evidence))
    return _merge(errors, check_pii(ws))
