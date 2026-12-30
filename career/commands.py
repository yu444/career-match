"""Command implementations; each returns the process exit code."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from career import UsageError, checks, clock, csvdb, fetch, hints, jd, kpi, match, route, transitions
from career import ws as ws_mod

HUMAN_ONLY = frozenset({"approve", "verify", "final", "applied", "status"})

CHECKS: dict[str, Callable[[Path], list[str]]] = {
    "evidence": checks.check_evidence,
    "pii": checks.check_pii,
    "state": checks.check_state,
    "research": lambda ws: checks.check_research(ws, clock.today()),
    "opportunities": checks.check_opportunities,
    "prep": checks.check_prep,
    "offer": checks.check_offer,
    "feedback": checks.check_feedback,
}

TEMPLATES: dict[str, str] = {
    "01_state_and_roadmap.md": (
        "# State and roadmap\n\n## Baseline\n\n"
        "<!-- Agent fills ### Skills, ### Values, ### Work style and the other UC-05 headings. -->\n\n"
        "## Roadmap\n\n<!-- Agent fills the roadmap (UC-05). -->\n"
    ),
    "02_market_research.md": (
        "# Market research\n\n"
        '<!-- Agent adds "Last refreshed: YYYY-MM-DD", ## Role benchmarks and the other UC-06 sections. -->\n\n'
        "## Target companies\n\n<!-- One line per company: <Company> <vendor> <token> -->\n"
    ),
    "03_opportunities.csv": ",".join(csvdb.COLUMNS) + "\n",
    "04_master_evidence.md": (
        "# Master evidence\n\n"
        "<!-- One bullet per item, e.g. - E-001 [public] Cut build time from 40 min to 12 min -->\n"
    ),
    "05_interview_prep.md": (
        "# Interview prep\n\n"
        "<!-- Agent adds ## Dossier <id> and ## Offer <id> sections (UC-15, UC-17). -->\n"
    ),
    "06_feedback_log.md": "# Feedback log\n\n| date | id | event | detail |\n|---|---|---|---|\n",
}


def refuse_agent(command: str) -> None:
    """Raise ``UsageError`` for a human-only command run by an agent."""
    if command in HUMAN_ONLY and os.environ.get("CAREER_AGENT") == "1":
        raise UsageError(f"{command} is a human-only command; refused because CAREER_AGENT=1")


def cmd_init(ws: Path) -> int:
    """Create the workspace folders and files idempotently (UC-01)."""
    ws.mkdir(parents=True, exist_ok=True)
    for name in ws_mod.DIRS:
        path = ws / name
        if path.is_dir():
            print(f"exists {name}/")
        else:
            path.mkdir(parents=True)
            print(f"created {name}/")
    for name in ws_mod.FILES:
        path = ws / name
        if path.exists():
            print(f"exists {name}")
        else:
            ws_mod.atomic_write(path, TEMPLATES[name])
            print(f"created {name}")
    hints.hint("your files are ready. Next: career next")
    return 0


def cmd_check(ws: Path, name: str) -> int:
    """Run one content check, print its errors (or a success line) and return the exit code."""
    ws_mod.require_init(ws)
    errors = CHECKS[name](ws)
    if errors:
        for error in errors:
            print(error)
        return 1
    if name == "pii":
        for warning in checks.check_pii_warnings(ws):
            print(warning)
    if name == "evidence":
        text = ws_mod.strip_comments(
            (ws / checks.EVIDENCE_FILE).read_text(encoding="utf-8", errors="replace")
        )
        print(f"{len(checks.parse_evidence(text))} evidence bullets")
    elif name == "opportunities":
        print(f"{len(csvdb.read_rows(ws))} rows ok")
    else:
        print("ok")
    return 0


def cmd_next(ws: Path, research: bool) -> int:
    """Print the single next action (UC-02); writes nothing."""
    ws_mod.require_init(ws)
    line = route.next_action(ws, clock.today(), research)
    print(line)
    hints.next_hint(line)
    return 0


def cmd_fetch(ws: Path, source: str, what: str | list[str] | None = None,
              where: str | list[str] | None = None, country: str = "") -> int:
    """Fetch postings from the ATS boards or Adzuna and print the counts (UC-07, UC-08).

    For ``ats``, ``what`` and ``where`` are the repeatable filter lists (UC-07 Filters);
    for ``adzuna`` they are the single query strings and ``country`` is the Adzuna code (UC-08).
    """
    ws_mod.require_init(ws)
    filtering = False
    if source == "ats":
        errors = checks.check_research(ws, clock.today())
        if errors:
            for error in errors:
                print(error)
            hints.hint("fetch ats needs market research with target companies first. Ask the agent to write it.")
            return 1
        where_list = list(where or [])
        what_list = list(what or [])
        filtering = bool(where_list or what_list)
        result = fetch.fetch_ats(ws, where_list, what_list)
    else:
        result = fetch.fetch_adzuna(ws, country, str(what or ""), str(where or ""))
    for entry in result.failed:
        print(f"failed {entry}")
    line = f"saved {result.saved}, skipped {result.skipped}, failed {len(result.failed)}"
    if filtering:
        line += f", filtered {result.filtered}"
    print(line)
    return 3 if result.failed else 0


def cmd_import(ws: Path) -> int:
    """Import inbox job descriptions as NEW CSV rows and print the count (UC-09)."""
    ws_mod.require_init(ws)
    added, messages = jd.import_jds(ws)
    for message in messages:
        print(message)
    print(f"added {added}")
    if not added and not messages:
        hints.hint(f"no new job descriptions. Save each one as a .md or .txt file in {ws / 'inbox' / 'jds'}")
    elif added:
        hints.hint("next: ask the agent to score them (career next)")
    return 0


def cmd_targets(ws: Path) -> int:
    """Print the target-company table or its errors (UC-06)."""
    ws_mod.require_init(ws)
    text = ws_mod.strip_comments((ws / checks.RESEARCH_FILE).read_text(encoding="utf-8", errors="replace"))
    errors = checks.target_errors(text)
    if errors:
        for error in errors:
            print(error)
        return 1
    targets = checks.parse_targets(text)
    for target in targets:
        print(f"{target.company} {target.vendor or '-'} {target.token or '-'}")
    if not targets:
        hints.hint("no target companies yet. The agent adds them under '## Target companies' in 02_market_research.md")
    return 0


def cmd_gate_status(ws: Path) -> int:
    """Print the SCORED rows and the open gate-2 and gate-3 rows (UC-11)."""
    ws_mod.require_init(ws)
    lines = transitions.gate_status_lines(ws)
    for line in lines:
        print(line)
    hints.gate_hint(lines)
    return 0


def cmd_kpi(ws: Path) -> int:
    """Print the four KPI lines (UC-18); writes nothing."""
    ws_mod.require_init(ws)
    lines = kpi.report(ws, clock.today())
    for line in lines:
        print(line)
    if any("insufficient data" in line for line in lines):
        hints.hint("a rate appears after 20 applications (KPI-1) or 5 interviews (KPI-2); n is the count so far")
    return 0


def cmd_check_draft(ws: Path, id: str) -> int:
    """Run the UC-13 draft checks for ``id`` and print the errors or ``ok``."""
    ws_mod.require_init(ws)
    if not any(row["id"] == id for row in csvdb.read_rows(ws)):
        raise UsageError(f"unknown id: {id}")
    errors = checks.check_draft(ws, id)
    if errors:
        for error in errors:
            print(error)
        hints.hint(f"the drafts in {ws / 'outputs' / id} are missing or need fixing. Ask the agent to fix them (career next), then run this again.")
        return 1
    print("ok")
    hints.hint(f"the drafts pass. If you are happy with them: career verify {id}")
    return 0


def cmd_approve(ws: Path, id: str) -> int:
    """Approve a SCORED row (human-only, UC-11)."""
    refuse_agent("approve")
    ws_mod.require_init(ws)
    transitions.approve(ws, id)
    hints.hint(f"approved {id}. The agent writes the drafts next; then check them with: career check draft {id}")
    return 0


def cmd_verify(ws: Path, id: str) -> int:
    """Verify an APPROVED row's drafts (human-only, UC-13)."""
    refuse_agent("verify")
    ws_mod.require_init(ws)
    errors = transitions.verify(ws, id)
    if errors:
        for error in errors:
            print(error)
        hints.hint(f"the drafts in {ws / 'outputs' / id} are missing or need fixing. Ask the agent to fix them (career next), then run this again.")
        return 1
    hints.hint(f"verified {id}. Next: career final {id}")
    return 0


def cmd_final(ws: Path, id: str) -> int:
    """Write the final draft files for a VERIFIED row (human-only, UC-13)."""
    refuse_agent("final")
    ws_mod.require_init(ws)
    missing = transitions.final(ws, id)
    if missing:
        for error in missing:
            print(error)
        return 1
    hints.hint(f"final files are in {ws / 'outputs' / id}. Submit the application yourself, then: career applied {id}")
    return 0


def cmd_applied(ws: Path, id: str) -> int:
    """Record an application for a VERIFIED row (human-only, UC-14)."""
    refuse_agent("applied")
    ws_mod.require_init(ws)
    transitions.applied(ws, id)
    hints.hint(f"recorded {id} as applied. When you hear back: career status {id} INTERVIEW (or REJECTED)")
    return 0


def cmd_status(
    ws: Path,
    id: str,
    status: str | None,
    amount: str | None,
    loop_finished: bool,
    note: str | None,
) -> int:
    """Change a row's status or log an interview event (human-only, UC-14)."""
    refuse_agent("status")
    ws_mod.require_init(ws)
    if (status is not None) + bool(loop_finished) + (note is not None) != 1:
        raise UsageError("status needs exactly one of a new status, --loop-finished or --note")
    if amount is not None and status != "OFFER":
        raise UsageError("--amount is only allowed with OFFER")
    if status is not None:
        transitions.set_status(ws, id, status, amount)
    elif loop_finished:
        transitions.loop_finished(ws, id)
    else:
        transitions.note(ws, id, note)
    if status is not None:
        hints.row_hint(id, status)
    else:
        hints.hint(f"recorded for {id}; its status is unchanged")
    return 0


def cmd_match(resume: str | None, job: str | None, demo: bool = False, paste: bool = False) -> int:
    """Compare a resume with one job description's listed skills (UC-20); writes nothing."""
    if paste:
        if demo or resume is not None or job is not None:
            raise UsageError("match --paste takes no files and no --demo. Use it alone: career match --paste")
        resume_text, job_text = match.read_pasted()
    else:
        if demo:
            if resume is not None or job is not None:
                raise UsageError("match --demo takes no files. For your own files: career match <resume> <job>")
            resume, job = str(match.DEMO_RESUME), str(match.DEMO_JOB)
        elif resume is None or job is None:
            raise UsageError(
                "match needs two files: career match <resume> <job>. "
                "To paste the texts instead: career match --paste. To see a sample: career match --demo"
            )
        resume_text = match.read_text(resume)
        job_text = match.read_text(job)
    skills = match.load_skills()
    wanted = match.find(job_text, skills)
    named = set(match.find(resume_text, skills))
    if not wanted:
        print("match: no listed skills found in the job description")
    else:
        have = [name for name in wanted if name in named]
        missing = [name for name in wanted if name not in named]
        print(f"match: {len(have)}/{len(wanted)} skills ({len(have) * 100 // len(wanted)}%)")
        print("have: " + (", ".join(have) if have else "none"))
        print("missing: " + (", ".join(missing) if missing else "none"))
    if demo:
        hints.hint("this was sample data. For your own files: career match <resume> <job>")
    hints.hint("this counts only skill words from a fixed list. It does not measure how well you fit the job")
    hints.hint("add a missing skill to your resume only if you really have it")
    hints.hint(
        "a skill missed or wrong? Tell us at https://github.com/yu444/career-match/issues "
        "(a public page: do not paste your resume there)"
    )
    hints.hint("for the full workflow, start with: career init")
    return 0
