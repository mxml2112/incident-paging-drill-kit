"""Command line interface.

Exit codes: 0 nothing to act on, 1 findings (not ready, undecided severity,
lint findings, missed drill targets, refused update), 2 unusable input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import comms, drill, policy, readiness, render, report, severity
from .common import SEVERITIES, InputError, NoTimezone, load_json, parse_time


def _emit(args, doc=None, data=None, raw=None) -> None:
    """Write the output in the requested format to stdout or --output."""
    if args.format == "json":
        text = json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    elif raw is not None:
        text = raw
    elif args.format == "markdown":
        text = render.to_markdown(doc)
    else:
        text = render.to_text(doc)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)


def _record(path) -> dict:
    record = load_json(path)
    if not isinstance(record, dict):
        raise InputError(f"{path}: an incident record must be a JSON object")
    return record


def cmd_classify(args) -> int:
    record = _record(args.incident)
    result = severity.classify(load_json(args.criteria), record.get("facts"))
    _emit(args, severity.document(result, record.get("id", "")), {"id": record.get("id", ""), **result})
    return 0 if result["decided"] else 1


def cmd_ready(args) -> int:
    record = _record(args.incident)
    rules = load_json(args.policy) if args.policy else None
    if rules is not None:
        policy.validate(rules)
    result = readiness.check(record, rules)
    data = {**result, "findings": [f.to_dict() for f in result["findings"]]}
    _emit(args, readiness.document(result), data)
    return 0 if result["ready"] else 1


def cmd_simulate(args) -> int:
    try:
        at = parse_time(args.at)
    except NoTimezone as exc:
        raise InputError(f"--at: {exc}") from exc
    except ValueError as exc:
        raise InputError(f"--at is not an ISO 8601 timestamp: {args.at!r}") from exc
    result = policy.simulate(load_json(args.policy), args.severity, args.team, at, ack_after=args.ack_after)
    _emit(args, policy.simulation_document(result), result)
    return 0


def cmd_lint_policy(args) -> int:
    findings = policy.lint(load_json(args.policy))
    _emit(args, policy.lint_document(findings), {"findings": [f.to_dict() for f in findings]})
    return 1 if findings else 0


def cmd_drill(args) -> int:
    result = drill.run(load_json(args.scenario), load_json(args.policy), load_json(args.criteria))
    data = {**result, "fixes": report.fixes(result)}
    raw = report.to_html(result) if args.format == "html" else None
    _emit(args, report.document(result), data, raw=raw)
    return 0 if result["summary"]["result"] == "pass" else 1


def cmd_render_update(args) -> int:
    record = _record(args.incident)
    template = None
    if args.template:
        try:
            template = Path(args.template).read_text(encoding="utf-8")
        except OSError as exc:
            raise InputError(f"cannot read template {args.template}: {exc.strerror}") from exc
    try:
        text = comms.render(record, args.stage, args.audience, template)
    except comms.RenderRefused as refusal:
        if args.format == "json":
            _emit(args, data={"rendered": False, "reasons": refusal.reasons})
        else:
            sys.stderr.write("refused to render the update:\n" + "".join(f"  - {r}\n" for r in refusal.reasons))
        return 1
    data = {"rendered": True, "id": record.get("id", ""), "stage": args.stage, "audience": args.audience, "text": text}
    _emit(args, data=data, raw=text)
    return 0


def cmd_criteria_doc(args) -> int:
    text = severity.criteria_markdown(load_json(args.criteria), source=Path(args.criteria).as_posix())
    args.format = "markdown"
    _emit(args, raw=text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="drillkit",
        description="Incident Paging Drill Kit: classify, check readiness, simulate paging, lint the policy, "
                    "score drills, render status updates. Nothing here pages anyone.",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(name, handler, help_text, formats=("text", "json", "markdown")):
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(handler=handler)
        sub.add_argument("--format", choices=formats, default=formats[0], help="output format (default: %(default)s)")
        sub.add_argument("--output", metavar="FILE", help="write to FILE (UTF-8, LF) instead of stdout")
        return sub

    sub = add("classify", cmd_classify, "Propose a severity from the facts in an incident record.")
    sub.add_argument("incident", help="incident record (JSON)")
    sub.add_argument("--criteria", required=True, help="severity criteria (JSON)")

    sub = add("ready", cmd_ready, "Check an incident record before anyone is paged.")
    sub.add_argument("incident", help="incident record (JSON)")
    sub.add_argument("--policy", help="paging policy (JSON); enables the owning team check")

    sub = add("simulate", cmd_simulate, "Show who the paging policy would page, and when.")
    sub.add_argument("--policy", required=True, help="paging policy (JSON)")
    sub.add_argument("--severity", required=True, choices=SEVERITIES)
    sub.add_argument("--team", required=True, help="team key from the policy")
    sub.add_argument("--at", required=True, help="ISO 8601 time with UTC offset, e.g. 2026-03-10T02:30:00+00:00")
    sub.add_argument("--ack-after", type=float, metavar="MINUTES",
                     help="minutes until someone acknowledges (default: nobody does)")

    sub = add("lint-policy", cmd_lint_policy, "Find gaps and traps in a paging policy.")
    sub.add_argument("policy", help="paging policy (JSON)")

    sub = add("drill", cmd_drill, "Score a drill scenario against the targets in the paging policy.",
              formats=("text", "json", "markdown", "html"))
    sub.add_argument("scenario", help="drill scenario (JSON)")
    sub.add_argument("--policy", required=True, help="paging policy (JSON)")
    sub.add_argument("--criteria", required=True, help="severity criteria (JSON)")

    sub = add("render-update", cmd_render_update, "Fill a status update template from an incident record.")
    sub.add_argument("incident", help="incident record (JSON)")
    sub.add_argument("--stage", required=True, choices=comms.STAGES)
    sub.add_argument("--audience", choices=comms.AUDIENCES, default="customer")
    sub.add_argument("--template", metavar="FILE", help="custom template with {{placeholders}}")

    sub = add("criteria-doc", cmd_criteria_doc, "Generate the severity criteria document from the config.",
              formats=("markdown",))
    sub.add_argument("criteria", help="severity criteria (JSON)")
    return parser


def main(argv=None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse: 0 for --help, 2 for bad usage
        return exc.code if isinstance(exc.code, int) else 2
    if getattr(args, "ack_after", None) is not None:
        if args.ack_after < 0:
            sys.stderr.write("error: --ack-after cannot be negative\n")
            return 2
        if args.ack_after == int(args.ack_after):
            args.ack_after = int(args.ack_after)
    try:
        return args.handler(args)
    except InputError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
