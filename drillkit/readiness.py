"""Readiness check: is this escalation record fit to page someone with?

The check is deterministic. It never pages; it tells the human who is about
to page what is missing, and prepares the text the pager would carry.
"""

from __future__ import annotations

import re

from .common import SEVERITIES, Finding, NoTimezone, fmt_time, parse_time

# Fields required before paging, per declared severity.
REQUIRED_FIELDS = {
    "P1": ["summary", "impact", "scope", "started_at", "customer_contact", "owning_team", "tried"],
    "P2": ["summary", "impact", "scope", "started_at", "customer_contact", "owning_team", "tried"],
    "P3": ["summary", "impact", "scope", "started_at", "owning_team"],
    "P4": ["summary", "owning_team"],
}
# Severities that also need steps to reproduce or evidence.
EVIDENCE_REQUIRED = ("P1", "P2")
# Fields copied into the page. They reach phones and lock screens.
PAGER_FIELDS = ("summary", "impact", "scope")
TIMESTAMP_FIELDS = ("started_at", "detected_at")

FIELD_HINTS = {
    "summary": "One sentence: what is failing, for whom, since when.",
    "impact": "What the customer cannot do, in their terms.",
    "scope": "Who is affected: all customers, one customer, or which users.",
    "started_at": "First known failure time, ISO 8601 with a UTC offset.",
    "customer_contact": "Who the responder can reach at the customer (kept in the helpdesk, not sent to the pager).",
    "owning_team": "The team key from the paging policy.",
    "tried": "What has been tried so far. 'Nothing yet' is a valid answer; an empty field is not.",
}

URGENCY_PATTERNS = [
    (re.compile(r"\basap\b", re.I), "ASAP"),
    (re.compile(r"\bas soon as possible\b", re.I), "as soon as possible"),
    (re.compile(r"\burgent\w*\b\s*!+|\bURGENT\b"), "urgent"),
    (re.compile(r"!{2,}"), "repeated exclamation marks"),
    (re.compile(r"\bimmediately\b|\bright now\b", re.I), "immediately / right now"),
]
VAGUE_SYMPTOMS = re.compile(
    r"\b(not working|isn't working|doesn't work|does not work|stopped working|broken|"
    r"is down|are down|having issues|has issues|problems? with)\b",
    re.I,
)
# Signs that the text names something a responder could observe.
OBSERVABLE = re.compile(
    r"\b(errors?|returns?|returned|time(?:s|d)? ?out|timeouts?|fails?|failed|failing|rejected|"
    r"blank|missing|cannot|can't|unable to|slow|latency|http|status|stuck|redirect\w*|"
    r"duplicat\w*|delay\w*|queu\w*)\b|\"[^\"]+\"",
    re.I,
)
PERSONAL_DATA = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "an e-mail address"),
    (re.compile(r"\+\d[\d\s().-]{7,}\d|\(\d{3}\)\s*\d{3}[-.\s]\d{4}|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b|\b\d{3}[-.\s]\d{4}\b"),
     "a phone number"),
    (re.compile(r"\b\d{9,}\b"), "a long number that may be a personal or account identifier"),
]


def _text(record, field) -> str:
    value = record.get(field)
    return value.strip() if isinstance(value, str) else ""


def check(record, policy=None) -> dict:
    """Return {'ready': bool, 'findings': [Finding, ...], ...} for a record."""
    findings: list[Finding] = []
    severity = record.get("declared_severity")
    if not isinstance(severity, str) or severity not in SEVERITIES:
        severity = severity if isinstance(severity, str) else (None if severity is None else str(severity))
        findings.append(Finding(
            "severity-missing", "error",
            "No severity has been declared for this record." if not severity
            else f"'{severity}' is not a severity (expected P1-P4).",
            "Run 'classify', then have a human set 'declared_severity'. Checked against P1 requirements meanwhile.",
            "declared_severity",
        ))
        severity_for_rules = "P1"
    else:
        severity_for_rules = severity

    for field in REQUIRED_FIELDS[severity_for_rules]:
        if not _text(record, field):
            findings.append(Finding(
                "missing-field", "error",
                f"'{field}' is required before a {severity_for_rules} page and is empty.",
                FIELD_HINTS[field], field,
            ))
    if severity_for_rules in EVIDENCE_REQUIRED and not (_text(record, "steps_to_reproduce") or _text(record, "evidence")):
        findings.append(Finding(
            "missing-evidence", "error",
            "Neither 'steps_to_reproduce' nor 'evidence' is filled in.",
            "Give the responder something to look at: the steps, an error text, a request id or a time window.",
            "steps_to_reproduce",
        ))

    for field in PAGER_FIELDS:
        text = _text(record, field)
        if not text:
            continue
        words = [label for pattern, label in URGENCY_PATTERNS if pattern.search(text)]
        if words:
            findings.append(Finding(
                "vague-language", "warning",
                f"'{field}' carries urgency words instead of facts: {', '.join(words)}.",
                "The severity already states the urgency. Replace the words with what is observed.",
                field,
            ))
        for pattern, label in PERSONAL_DATA:
            if pattern.search(text):
                findings.append(Finding(
                    "personal-data", "error",
                    f"'{field}' is sent to the pager and contains {label}.",
                    "Move contact details to 'customer_contact'; refer to people by role in pager fields.",
                    field,
                ))
    summary = _text(record, "summary")
    vague = VAGUE_SYMPTOMS.search(summary)
    if vague and not OBSERVABLE.search(VAGUE_SYMPTOMS.sub("", summary)):
        findings.append(Finding(
            "no-observable-symptom", "error",
            f"The summary says '{vague.group(0)}' without an observable symptom.",
            "Say what a responder would see: the error text, the status code, the step that fails.",
            "summary",
        ))

    times = {}
    for field in TIMESTAMP_FIELDS:
        text = _text(record, field)
        if not text:
            continue
        try:
            times[field] = parse_time(text)
        except NoTimezone:
            findings.append(Finding(
                "timestamp-without-timezone", "error",
                f"'{field}' is '{text}' with no timezone.",
                "Write it with a UTC offset, for example 2026-03-10T02:10:00+00:00.",
                field,
            ))
        except ValueError:
            findings.append(Finding(
                "timestamp-invalid", "error",
                f"'{field}' is '{text}', which is not an ISO 8601 timestamp.",
                "Write it as YYYY-MM-DDTHH:MM:SS+HH:MM.",
                field,
            ))
    if len(times) == 2 and times["started_at"] > times["detected_at"]:
        findings.append(Finding(
            "start-after-detection", "warning",
            "'started_at' is later than 'detected_at'.",
            "Check both times and their offsets; an incident cannot be detected before it starts.",
            "started_at",
        ))

    team = _text(record, "owning_team")
    if policy is not None:
        teams = policy.get("teams", {}) if isinstance(policy, dict) else {}
        if team and team not in teams:
            findings.append(Finding(
                "unknown-team", "error",
                f"Owning team '{team}' does not exist in the paging policy.",
                f"Use one of: {', '.join(sorted(teams))}.",
                "owning_team",
            ))
        rule = (policy.get("severity_rules", {}) if isinstance(policy, dict) else {}).get(severity, {})
        if severity in SEVERITIES and rule.get("action", "none") == "none":
            findings.append(Finding(
                "severity-does-not-page", "warning",
                f"{severity} never pages under this policy.",
                "Route it through the normal queue; do not page for it.",
                "declared_severity",
            ))

    errors = sum(1 for f in findings if f.level == "error")
    result = {
        "id": record.get("id", ""),
        "severity": severity if severity in SEVERITIES else None,
        "owning_team": team,
        "ready": errors == 0,
        "errors": errors,
        "warnings": len(findings) - errors,
        "findings": findings,
        "pager_text": None,
    }
    if result["ready"]:
        result["pager_text"] = pager_text(record, times.get("started_at"))
    return result


def pager_text(record, started=None) -> str:
    """The text a human would paste into the on-call paging tool."""
    lines = [f"[{record.get('declared_severity')}] {record.get('id', '')} {_text(record, 'summary')}".strip()]
    for label, field in (("Impact", "impact"), ("Scope", "scope")):
        if _text(record, field):
            lines.append(f"{label}: {_text(record, field)}")
    if started is not None:
        lines.append(f"Started: {fmt_time(started)}")
    lines.append(f"Team: {_text(record, 'owning_team')}")
    return "\n".join(lines)


def _count(number, noun) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def document(result) -> list:
    title = "Readiness check" + (f": {result['id']}" if result["id"] else "")
    verdict = "READY to page" if result["ready"] else "NOT READY"
    doc = [
        ("h1", title),
        ("kv", [
            ("Declared severity", result["severity"] or "not declared"),
            ("Owning team", result["owning_team"] or "not set"),
            ("Result", f"{verdict} ({_count(result['errors'], 'error')}, {_count(result['warnings'], 'warning')})"),
        ]),
    ]
    if result["findings"]:
        doc += [("h2", "Findings"), ("findings", result["findings"])]
    if result["pager_text"]:
        doc += [
            ("h2", "Prepared pager text"),
            ("pre", result["pager_text"]),
            ("p", "The tool prepares and checks. A human sends the page."),
        ]
    else:
        doc.append(("p", "Fix the errors and run the check again before anyone is paged."))
    return doc
