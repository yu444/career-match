"""Plain-language hints for a person at the terminal.

Hints go to stderr so that stdout stays exactly what the use cases define (agents read stdout).
They are off when ``CAREER_AGENT=1``.
"""

from __future__ import annotations

import os
import sys

START = (
    "Start here:\n"
    "  career match <resume> <job>   which of a job's skills your resume names (no setup needed; sample: career match --demo)\n"
    "  career next          what to do now\n"
    "  career gate status   roles waiting for your decision\n"
    "First time: career init. Add --help to any command for its options."
)

_NEXT: dict[str, str] = {
    "onboarding": "your profile or evidence is empty. Ask the agent to run onboarding "
    "(in Claude Code: follow prompts/orchestrator.md).",
    "roadmap": "the roadmap is empty. Ask the agent to write it.",
    "market-research": "market research is missing or out of date. Ask the agent to refresh it.",
    "import": "job descriptions are waiting in inbox/jds/. Run: career import",
    "score": "new roles need scores. Ask the agent to score them.",
    "draft": "an approved role needs its resume draft. Ask the agent to write it.",
    "prepare-application": "a verified role needs its application notes. Ask the agent to write them.",
    "interview-prep": "an interview is coming. Ask the agent to prepare the dossier.",
    "offer-prep": "you have an offer. Ask the agent to prepare the offer notes.",
    "feedback-review": "time to review what worked. Ask the agent to run the feedback review.",
    "idle": "nothing to do. To find roles: career fetch ats, or put job descriptions in inbox/jds/.",
}
_WAIT: dict[str, str] = {
    "gate-1": "your turn. See the scored roles with: career gate status. Then: career approve <id>",
    "gate-2": "your turn. Read the drafts in outputs/<id>/, then: career verify <id>",
    "gate-3": "your turn. Run career final <id>, submit the application yourself, then: career applied <id>",
}


_ROW: dict[str, str] = {
    "NEW": "{id} has no scores yet. Ask the agent to score it (career next).",
    "SCORED": "{id} is waiting for your choice. If you want it: career approve {id}",
    "APPROVED": "{id} is approved. Check its drafts with: career check draft {id}, then: career verify {id}",
    "VERIFIED": "{id} is verified. Run career final {id}, submit it yourself, then: career applied {id}",
    "APPLIED": "{id} is applied. When you hear back: career status {id} INTERVIEW (or REJECTED)",
    "INTERVIEW": '{id} is at interview. Then: career status {id} OFFER --amount "SGD 160000" (or REJECTED)',
    "OFFER": "{id} has an offer. Ask the agent for the offer notes (career next).",
    "REJECTED": "{id} is closed (rejected).",
    "WITHDRAWN": "{id} is closed (withdrawn).",
}


def row_hint(id: str, status: str) -> None:
    """Say where a row stands and the command that fits it."""
    text = _ROW.get(status)
    if text:
        hint(text.format(id=id))


def usage_hint(message: str) -> None:
    """Add the way forward to a usage error about an unknown id or a wrong row status."""
    if message.startswith("cannot read as text:"):
        hint(
            "save the file as plain text (.txt) or Word (.docx) first, then run this again. "
            "PDF and old .doc files cannot be read"
        )
        return
    if message.startswith("cannot read as Word:"):
        hint("open the file in Word and save it again, or save it as plain text (.txt), then run this again")
        return
    if message.startswith("unknown id:"):
        hint("list the ids with: career gate status (all rows are in 03_opportunities.csv)")
        return
    id, sep, rest = message.partition(" is ")
    if sep and "; " in rest and " needs " in rest:
        row_hint(id, rest.split(";", 1)[0])


def hint(text: str) -> None:
    """Print one hint line to stderr unless an agent is running the command."""
    if os.environ.get("CAREER_AGENT") != "1":
        print(f"hint: {text}", file=sys.stderr)


def next_hint(line: str) -> None:
    """Explain the ``career next`` line."""
    words = line.split()
    text = _WAIT.get(words[1]) if words[0] == "WAIT" and len(words) > 1 else _NEXT.get(words[0])
    if text:
        hint(text)


def gate_hint(lines: list[str]) -> None:
    """Explain the ``career gate status`` lines, or say that nothing is waiting."""
    if not lines:
        hint("nothing is waiting for your decision. Run: career next")
        return
    if any(not line.startswith("gate-") for line in lines):
        hint("scores are 1 (low) to 5: S skill match, C scope, P pay, G growth. To pick a role: career approve <id>")
    if any(line.startswith("gate-2 ") for line in lines):
        hint("gate-2 <id>: read the drafts in outputs/<id>/, then: career verify <id>")
    if any(line.startswith("gate-3 ") for line in lines):
        hint("gate-3 <id>: run career final <id>, submit it yourself, then: career applied <id>")
