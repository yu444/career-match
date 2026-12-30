"""``python -m career`` entry point."""

from __future__ import annotations

import argparse
import sys

from career import EXIT_ENV, EXIT_USAGE, NetError, NotInitialised, UsageError, __version__, commands, fetch, hints
from career import ws as ws_mod


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="career",
        description="Career Development Agent CLI.",
        epilog=hints.START,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"career {__version__}")
    parser.add_argument("--workspace", default=None, help="folder with your career files (default: workspace/)")
    subcommands = parser.add_subparsers(dest="command")
    init = subcommands.add_parser("init", help="create the workspace files and folders")
    init.add_argument("--workspace", default=argparse.SUPPRESS)
    match_cmd = subcommands.add_parser("match", help="compare a resume with one job description")
    match_cmd.add_argument("resume", nargs="?", help="your resume: plain text (.txt or .md) or Word (.docx)")
    match_cmd.add_argument("job", nargs="?", help="the job description: plain text or Word (.docx)")
    match_cmd.add_argument("--demo", action="store_true", help="show a sample result; takes no files")
    match_cmd.add_argument(
        "--paste", action="store_true", help="paste both texts here instead of files; type END after each"
    )
    match_cmd.add_argument("--workspace", default=argparse.SUPPRESS)
    check = subcommands.add_parser("check", help="run a workspace content check")
    check.add_argument("name", choices=[*commands.CHECKS, "draft"])
    check.add_argument("id", nargs="?", help="role id, only for: check draft <id>")
    check.add_argument("--workspace", default=argparse.SUPPRESS)
    next_cmd = subcommands.add_parser("next", help="print the single next action")
    next_cmd.add_argument("--research", action="store_true", help="ask for a market research refresh now")
    next_cmd.add_argument("--workspace", default=argparse.SUPPRESS)
    targets = subcommands.add_parser("targets", help="print the target-company table")
    targets.add_argument("--workspace", default=argparse.SUPPRESS)
    fetch_cmd = subcommands.add_parser("fetch", help="fetch job postings")
    fetch_sources = fetch_cmd.add_subparsers(dest="source", required=True)
    ats = fetch_sources.add_parser("ats", help="fetch the target companies' ATS boards")
    ats.add_argument("--where", action="append", default=[], help="keep postings whose location contains this text")
    ats.add_argument("--what", action="append", default=[], help="keep postings whose title contains this text")
    ats.add_argument("--workspace", default=argparse.SUPPRESS)
    adzuna = fetch_sources.add_parser("adzuna", help="fetch one Adzuna results page")
    adzuna.add_argument("--country", required=True, type=str.lower, choices=fetch.COUNTRIES,
                        help="country to search, upper or lower case; there is no default")
    adzuna.add_argument("--what", required=True, help="job title words, e.g. \"ai engineer\"")
    adzuna.add_argument("--where", required=True, help="place, e.g. berlin")
    adzuna.add_argument("--workspace", default=argparse.SUPPRESS)
    import_cmd = subcommands.add_parser("import", help="import inbox job descriptions")
    import_cmd.add_argument("--workspace", default=argparse.SUPPRESS)
    gate = subcommands.add_parser("gate", help="show the shortlist gate")
    gate_subs = gate.add_subparsers(dest="gate_command", required=True)
    gate_status = gate_subs.add_parser("status", help="print the shortlist and open gates")
    gate_status.add_argument("--workspace", default=argparse.SUPPRESS)
    for name, help_text in (
        ("approve", "approve a SCORED row (human-only)"),
        ("verify", "verify an APPROVED row's drafts (human-only)"),
        ("final", "write the final draft files (human-only)"),
        ("applied", "record an application (human-only)"),
    ):
        command = subcommands.add_parser(name, help=help_text)
        command.add_argument("id", help="the role id, first word of each line in: career gate status")
        command.add_argument("--workspace", default=argparse.SUPPRESS)
    status = subcommands.add_parser("status", help="change a row status or log an interview event")
    status.add_argument("id", help="the role id, first word of each line in: career gate status")
    status.add_argument("new_status", nargs="?", choices=["INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN"])
    status.add_argument("--amount", help="with OFFER: currency and amount, e.g. \"EUR 60000\"")
    status.add_argument("--loop-finished", action="store_true", help="the interview rounds are over")
    status.add_argument("--note", help="an interview question you could not answer")
    status.add_argument("--workspace", default=argparse.SUPPRESS)
    kpi_cmd = subcommands.add_parser("kpi", help="print the KPI report")
    kpi_cmd.add_argument("--workspace", default=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, dispatch one command and return the process exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    try:
        if args.command == "match":
            return commands.cmd_match(args.resume, args.job, args.demo, args.paste)
        workspace = ws_mod.resolve(args.workspace)
        if workspace.is_dir():
            ws_mod.clean_tmp(workspace)
        if args.command == "init":
            return commands.cmd_init(workspace)
        if args.command == "check":
            if args.name == "draft":
                if args.id is None:
                    raise UsageError("check draft needs an id")
                return commands.cmd_check_draft(workspace, args.id)
            if args.id is not None:
                raise UsageError(f"check {args.name} takes no id")
            return commands.cmd_check(workspace, args.name)
        if args.command == "next":
            return commands.cmd_next(workspace, args.research)
        if args.command == "targets":
            return commands.cmd_targets(workspace)
        if args.command == "fetch":
            return commands.cmd_fetch(workspace, args.source, getattr(args, "what", None), getattr(args, "where", None),
                                      getattr(args, "country", ""))
        if args.command == "import":
            return commands.cmd_import(workspace)
        if args.command == "gate":
            return commands.cmd_gate_status(workspace)
        if args.command == "approve":
            return commands.cmd_approve(workspace, args.id)
        if args.command == "verify":
            return commands.cmd_verify(workspace, args.id)
        if args.command == "final":
            return commands.cmd_final(workspace, args.id)
        if args.command == "applied":
            return commands.cmd_applied(workspace, args.id)
        if args.command == "status":
            return commands.cmd_status(
                workspace, args.id, args.new_status, args.amount, args.loop_finished, args.note
            )
        if args.command == "kpi":
            return commands.cmd_kpi(workspace)
        parser.print_usage(sys.stderr)
        return EXIT_USAGE
    except (NotInitialised, NetError) as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_ENV
    except UsageError as exc:
        print(str(exc), file=sys.stderr)
        hints.usage_hint(str(exc))
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
