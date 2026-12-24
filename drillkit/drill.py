"""Drill runner: replay a scripted scenario and score it against written targets.

A scenario has two tracks. 'injects' are what the facilitator reveals over
time (with the facts each one establishes). 'actions' are what the
participants did, with timestamps. The runner merges both into one timeline,
measures the intervals that matter, compares them with the targets in the
paging policy, and lists deviations from the runbook.

Nothing here judges people. It measures the process against what the team
wrote down beforehand.
"""

from __future__ import annotations

from datetime import datetime

from . import policy as policy_mod
from . import severity as severity_mod
from .common import SEVERITIES, InputError, NoTimezone, as_minutes, parse_time, severity_rank

ACTION_TYPES = (
    "declare_severity", "readiness_check", "page_sent", "acknowledged",
    "customer_update", "status_page_update", "resolved", "note",
)
TARGET_KEYS = policy_mod.TARGET_KEYS


def _time(value, where) -> datetime:
    try:
        return parse_time(value)
    except NoTimezone as exc:
        raise InputError(f"{where}: {exc}") from exc
    except ValueError as exc:
        raise InputError(f"{where}: not an ISO 8601 timestamp ({value!r})") from exc


def _load(scenario):
    if not isinstance(scenario, dict):
        raise InputError("drill scenario must be a JSON object")
    for key in ("id", "title", "started_at", "team"):
        if not scenario.get(key):
            raise InputError(f"drill scenario needs '{key}'")
    for key in ("id", "title", "team", "description"):
        if not isinstance(scenario.get(key, ""), str):
            raise InputError(f"drill scenario: '{key}' must be text")
    if not isinstance(scenario.get("roles", {}), dict):
        raise InputError("drill scenario: 'roles' must be an object of role -> person")
    start = _time(scenario["started_at"], "started_at")
    injects, actions = [], []
    for index, inject in enumerate(scenario.get("injects") or []):
        where = f"injects[{index}]"
        if not isinstance(inject, dict) or not inject.get("text") or not isinstance(inject["text"], str):
            raise InputError(f"{where} needs 'text'")
        if not isinstance(inject.get("facts") or {}, dict):
            raise InputError(f"{where}: 'facts' must be an object")
        injects.append({**inject, "_at": _time(inject.get("at"), where)})
    for index, action in enumerate(scenario.get("actions") or []):
        where = f"actions[{index}]"
        if not isinstance(action, dict) or action.get("type") not in ACTION_TYPES:
            raise InputError(f"{where}: 'type' must be one of {', '.join(ACTION_TYPES)}")
        for key in ("actor", "note"):
            if not isinstance(action.get(key) or "", str):
                raise InputError(f"{where}: '{key}' must be text")
        if action["type"] == "declare_severity" and action.get("severity") not in SEVERITIES:
            raise InputError(f"{where}: declare_severity needs 'severity' P1-P4")
        if action["type"] == "readiness_check" and action.get("result") not in ("pass", "fail"):
            raise InputError(f"{where}: readiness_check needs 'result' pass or fail")
        if action["type"] == "page_sent" and not (isinstance(action.get("team"), str) and action["team"]):
            raise InputError(f"{where}: page_sent needs 'team'")
        actions.append({**action, "_at": _time(action.get("at"), where)})
    if not injects:
        raise InputError("drill scenario needs at least one inject")
    for event in injects + actions:
        if event["_at"] < start:
            raise InputError(f"an event at {event['at']} is before started_at")
    injects.sort(key=lambda e: e["_at"])
    actions.sort(key=lambda e: e["_at"])
    return start, injects, actions


def _metric(key, label, value, target, start=0, detail=""):
    if target is None:
        status = "info" if value is not None else "not recorded"
    elif value is None:
        status = "not done"
    else:
        status = "met" if value <= target else "missed"
    return {
        "key": key, "label": label, "minutes": value, "target_minutes": target,
        "status": status, "from_minutes": start, "detail": detail,
    }


def _action_text(action) -> str:
    kind, note = action["type"], (action.get("note") or "").strip()
    if kind == "declare_severity":
        text = f"Declared {action['severity']}"
    elif kind == "readiness_check":
        text = f"Readiness check: {action['result']}"
    elif kind == "page_sent":
        text = f"Paged team '{action['team']}'"
    elif kind == "acknowledged":
        text = "Page acknowledged"
    elif kind == "customer_update":
        text = "Customer update sent"
    elif kind == "status_page_update":
        text = "Status page updated"
    elif kind == "resolved":
        text = "Incident resolved"
    else:
        return note or "Note"
    return f"{text}. {note}" if note else f"{text}."


def run(scenario, policy, criteria) -> dict:
    """Score a drill scenario. Pure: the result depends only on the three inputs."""
    start, injects, actions = _load(scenario)
    policy_mod.validate(policy)
    severity_mod.validate_criteria(criteria)
    team = scenario["team"]
    if team not in policy["teams"]:
        raise InputError(f"scenario team '{team}' is not in the paging policy")
    for index, inject in enumerate(injects):
        # A wrong value must not hide behind a later inject that overwrites it.
        try:
            severity_mod.normalize_facts(criteria, inject.get("facts"))
        except InputError as exc:
            raise InputError(f"inject at {inject['at']}: {exc}") from exc

    def minute(moment):
        return as_minutes(moment - start)

    def first(kind, predicate=lambda a: True):
        return next((a for a in actions if a["type"] == kind and predicate(a)), None)

    def facts_at(moment):
        known = {}
        for inject in injects:
            if inject["_at"] <= moment:
                known.update({k: v for k, v in (inject.get("facts") or {}).items() if v is not None})
        return known

    declarations = [a for a in actions if a["type"] == "declare_severity"]
    final_classification = severity_mod.classify(criteria, facts_at(max(e["_at"] for e in injects)))
    severity = declarations[-1]["severity"] if declarations else final_classification["handle_as"]
    targets = {key: None for key in TARGET_KEYS}
    targets.update((policy.get("targets") or {}).get(severity) or {})

    deviations = []

    def deviate(code, moment, message, action=None):
        deviations.append({"code": code, "minutes": minute(moment), "message": message})
        if action is not None:
            action.setdefault("_flags", []).append(code)

    # Severity declarations against the criteria, using only facts known at the time.
    for index, action in enumerate(declarations):
        proposal = severity_mod.classify(criteria, facts_at(action["_at"]))
        if severity_rank(action["severity"]) > severity_rank(proposal["handle_as"]):
            reason = (
                f"the criteria propose {proposal['proposed']}" if proposal["decided"]
                else f"the criteria say to handle it as {proposal['handle_as']} ({proposal['message']})"
            )
            deviate("severity-below-criteria", action["_at"],
                    f"Declared {action['severity']} at +{minute(action['_at'])} min, but from the facts known "
                    f"at that time {reason}.", action)
        if index and action["severity"] != declarations[index - 1]["severity"] and not (action.get("note") or "").strip():
            deviate("severity-changed-without-note", action["_at"],
                    f"Severity changed from {declarations[index - 1]['severity']} to {action['severity']} at "
                    f"+{minute(action['_at'])} min with no note saying which fact changed.", action)

    # Pages: readiness first, and to the owning team.
    for action in (a for a in actions if a["type"] == "page_sent"):
        passed = any(a["type"] == "readiness_check" and a["result"] == "pass" and a["_at"] <= action["_at"]
                     for a in actions)
        if not passed:
            deviate("page-before-readiness", action["_at"],
                    f"Page sent to '{action['team']}' at +{minute(action['_at'])} min before the readiness check passed.",
                    action)
        if action["team"] != team:
            deviate("paged-wrong-team", action["_at"],
                    f"Paged '{action['team']}' at +{minute(action['_at'])} min; the owning team is '{team}'.", action)

    declared = declarations[0] if declarations else None
    page = first("page_sent", lambda a: a["team"] == team)
    ack = first("acknowledged", lambda a: page is not None and a["_at"] >= page["_at"])
    updates = [a for a in actions if a["type"] == "customer_update"]
    status_page = first("status_page_update")
    resolved = first("resolved")

    # Update cadence: gaps between customer updates, up to resolution.
    cadence = targets["update_cadence_minutes"]
    points = [u["_at"] for u in updates if resolved is None or u["_at"] <= resolved["_at"]]
    if points and resolved is not None:
        points.append(resolved["_at"])
    gaps = [(a, b, as_minutes(b - a)) for a, b in zip(points, points[1:])]
    longest = max((gap for _, _, gap in gaps), default=None)
    if cadence is not None:
        for a, b, gap in gaps:
            if gap > cadence:
                deviate("update-gap", b,
                        f"No customer update between +{minute(a)} and +{minute(b)} min "
                        f"({gap} min; the cadence is {cadence} min).")

    metrics = [
        _metric("declare", "Time to declare severity", minute(declared["_at"]) if declared else None,
                targets["declare_minutes"], detail="from the first inject to the first declaration"),
        _metric("page", "Time to page the owning team", minute(page["_at"]) if page else None,
                targets["page_minutes"], detail="from the first inject to the page that reached the owning team"),
        _metric("acknowledge", "Time to acknowledge", as_minutes(ack["_at"] - page["_at"]) if ack else None,
                targets["acknowledge_minutes"], start=minute(page["_at"]) if page else 0,
                detail="from that page to the acknowledgement"),
        _metric("first_update", "Time to first customer update", minute(updates[0]["_at"]) if updates else None,
                targets["first_update_minutes"], detail="from the first inject to the first customer update"),
        _metric("cadence", "Longest gap between customer updates", longest,
                cadence if (longest is not None or not updates) else None,
                start=minute(points[0]) if points else 0,
                detail="between consecutive customer updates, up to resolution"),
        _metric("status_page", "Time to status page update", minute(status_page["_at"]) if status_page else None,
                targets["status_page_minutes"], detail="from the first inject to the first status page update"),
        _metric("resolve", "Time to resolve", minute(resolved["_at"]) if resolved else None, None,
                detail="from the first inject to resolution; shown for context, not scored"),
    ]

    # What the policy would have done with the page that reached the owning team.
    policy_events = []
    if page is not None:
        waited = as_minutes(ack["_at"] - page["_at"]) if ack else None
        simulated = policy_mod.simulate(policy, severity, team, page["_at"], ack_after=waited)
        if simulated["action"] == "page":
            for entry in simulated["timeline"]:
                who = entry["person"] or "no one on call: schedule gap"
                policy_events.append((datetime.fromisoformat(entry["at"]),
                                      f"Policy pages the {entry['step']} ({who})."))
            if simulated["exhausted_at"]:
                policy_events.append((datetime.fromisoformat(simulated["exhausted_at"]),
                                      "Policy: escalation chain exhausted with no acknowledgement."))
        else:
            policy_events.append((page["_at"], f"Policy: {simulated['decision']}"))

    timeline = []
    for inject in injects:
        timeline.append((inject["_at"], 0, {"kind": "inject", "actor": "Facilitator", "text": inject["text"], "deviations": []}))
    for action in actions:
        timeline.append((action["_at"], 1, {
            "kind": "action", "type": action["type"], "actor": action.get("actor", ""),
            "text": _action_text(action), "deviations": action.get("_flags", []),
        }))
    for moment, text in policy_events:
        timeline.append((moment, 2, {"kind": "policy", "actor": "Paging policy", "text": text, "deviations": []}))
    timeline.sort(key=lambda item: (item[0], item[1]))
    deviations.sort(key=lambda d: d["minutes"])

    scored = [m for m in metrics if m["target_minutes"] is not None]
    met = sum(1 for m in scored if m["status"] == "met")
    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "description": scenario.get("description", ""),
        "started_at": start.isoformat(),
        "team": team,
        "severity": severity,
        "criteria_proposal": final_classification["proposed"] or f"undecided ({', '.join(final_classification['candidates'])})",
        "roles": scenario.get("roles", {}),
        "metrics": metrics,
        "deviations": deviations,
        "timeline": [{"minutes": minute(moment), "at": moment.isoformat(), **entry} for moment, _, entry in timeline],
        "update_minutes": [minute(u["_at"]) for u in updates],
        "summary": {
            "targets_met": met,
            "targets_total": len(scored),
            "deviations": len(deviations),
            "result": "pass" if met == len(scored) and not deviations else "needs work",
        },
    }
