"""Paging policy and on-call schedule: simulation and lint.

The policy is plain JSON: business hours, which severities page and when,
and per team its rotations (weekly shifts in a stated UTC offset) and its
escalation chain with acknowledgement timeouts.

Timezones are fixed UTC offsets ("+00:00", "-05:00"). That keeps the kit on
the standard library on every platform; the cost is that daylight saving
changes are a manual edit to the policy.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .common import SEVERITIES, Finding, InputError, as_minutes, fmt_time

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TARGET_KEYS = (
    "declare_minutes", "page_minutes", "acknowledge_minutes",
    "first_update_minutes", "update_cadence_minutes", "status_page_minutes",
)
DAY = 1440
WEEK = 7 * DAY
_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_CLOCK = re.compile(r"^(\d{2}):(\d{2})$")


# --------------------------------------------------------------------------
# Parsing and validation
# --------------------------------------------------------------------------

def _offset_minutes(text) -> int:
    match = _OFFSET.match(text) if isinstance(text, str) else None
    if not match:
        raise InputError(f"utc_offset must look like '+00:00' or '-05:00', got {text!r}")
    minutes = int(match.group(2)) * 60 + int(match.group(3))
    if int(match.group(3)) > 59 or minutes > 14 * 60:
        raise InputError(f"utc_offset {text!r} is not a real offset (they run from -12:00 to +14:00)")
    return -minutes if match.group(1) == "-" else minutes


def _offset_of(obj) -> int:
    """Offset in minutes; a missing offset is read as UTC (and reported by lint)."""
    return _offset_minutes(obj["utc_offset"]) if obj.get("utc_offset") else 0


def _clock(text, allow_24=False) -> int:
    match = _CLOCK.match(text) if isinstance(text, str) else None
    if match:
        minutes = int(match.group(1)) * 60 + int(match.group(2))
        if int(match.group(2)) < 60 and (minutes < DAY or (allow_24 and minutes == DAY)):
            return minutes
    raise InputError(f"time must look like '08:00', got {text!r}")


def _days(obj, where) -> list:
    days = obj.get("days")
    if not isinstance(days, list) or not days or any(d not in DAYS for d in days):
        raise InputError(f"{where}: 'days' must be a non-empty list drawn from {', '.join(DAYS)}")
    return days


def validate(policy) -> None:
    """Raise InputError when the policy cannot be interpreted at all."""
    if not isinstance(policy, dict) or not isinstance(policy.get("teams"), dict) or not policy["teams"]:
        raise InputError("paging policy needs a non-empty 'teams' object")
    hours = policy.get("business_hours")
    if not isinstance(hours, dict):
        raise InputError("paging policy needs 'business_hours'")
    _days(hours, "business_hours")
    if _clock(hours.get("start")) >= _clock(hours.get("end"), allow_24=True):
        raise InputError(
            "business_hours: 'end' must be later than 'start' on the same day "
            "(hours that cross midnight are not supported)"
        )
    _offset_of(hours)
    if not isinstance(policy.get("severity_rules"), dict):
        raise InputError("paging policy needs 'severity_rules'")
    for severity, rule in policy["severity_rules"].items():
        if severity not in SEVERITIES or not isinstance(rule, dict) or rule.get("action") not in ("page", "notify", "none"):
            raise InputError(f"severity_rules.{severity}: expected P1-P4 with action page, notify or none")
        if rule.get("when", "always") not in ("always", "business_hours"):
            raise InputError(f"severity_rules.{severity}.when must be 'always' or 'business_hours'")
        if rule.get("otherwise", "notify") not in ("notify", "none"):
            raise InputError(f"severity_rules.{severity}.otherwise must be 'notify' or 'none'")
    targets = policy.get("targets", {})
    if not isinstance(targets, dict):
        raise InputError("'targets' must be an object keyed by severity")
    for severity, wanted in targets.items():
        if severity not in SEVERITIES or not isinstance(wanted, dict):
            raise InputError(f"targets.{severity}: expected P1-P4 with an object of targets in minutes")
        for name, minutes in wanted.items():
            if name not in TARGET_KEYS:
                raise InputError(f"targets.{severity}.{name} is not a target (known: {', '.join(TARGET_KEYS)})")
            if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or minutes <= 0:
                raise InputError(f"targets.{severity}.{name} must be a positive number of minutes, got {minutes!r}")
    for key, team in policy["teams"].items():
        if not isinstance(team, dict) or not isinstance(team.get("rotations"), dict):
            raise InputError(f"team '{key}' needs a 'rotations' object")
        if not isinstance(team.get("escalation"), list) or not team["escalation"]:
            raise InputError(f"team '{key}' needs a non-empty 'escalation' list")
        for name, rotation in team["rotations"].items():
            where = f"team '{key}' rotation '{name}'"
            if not isinstance(rotation, dict) or not isinstance(rotation.get("shifts"), list):
                raise InputError(f"{where} needs a 'shifts' list")
            _offset_of(rotation)
            for shift in rotation["shifts"]:
                if not isinstance(shift, dict) or not shift.get("person"):
                    raise InputError(f"{where}: every shift needs a 'person'")
                _days(shift, where)
                _clock(shift.get("start"))
                _clock(shift.get("end"), allow_24=True)
        for step in team["escalation"]:
            timeout = step.get("ack_timeout_minutes") if isinstance(step, dict) else None
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0 or not step.get("step"):
                raise InputError(f"team '{key}': every escalation step needs 'step' and a positive 'ack_timeout_minutes'")
            if not step.get("rotation") and not step.get("person"):
                raise InputError(f"team '{key}' step '{step['step']}' needs a 'rotation' or a 'person'")


# --------------------------------------------------------------------------
# Who is on call
# --------------------------------------------------------------------------

def _shift_span(shift):
    """(start minute, length in minutes); an end at or before the start wraps to the next day."""
    start, end = _clock(shift["start"]), _clock(shift["end"], allow_24=True)
    return start, (end - start if end > start else end + DAY - start)


def _week_minute(moment: datetime, offset: int) -> int:
    local = moment.astimezone(timezone(timedelta(minutes=offset)))
    return local.weekday() * DAY + local.hour * 60 + local.minute


def on_call(rotation, moment: datetime):
    """The person on call in a rotation at a moment, or None in a gap."""
    minute = _week_minute(moment, _offset_of(rotation))
    for shift in rotation["shifts"]:
        start, length = _shift_span(shift)
        for day in shift["days"]:
            if (minute - (DAYS.index(day) * DAY + start)) % WEEK < length:
                return shift["person"]
    return None


def is_business_hours(policy, moment: datetime) -> bool:
    hours = policy["business_hours"]
    minute = _week_minute(moment, _offset_of(hours))
    in_day = DAYS[minute // DAY] in hours["days"]
    return in_day and _clock(hours["start"]) <= minute % DAY < _clock(hours["end"], allow_24=True)


def next_business_start(policy, moment: datetime) -> datetime:
    """First minute at or after 'moment' that falls inside business hours."""
    probe = moment.replace(second=0, microsecond=0)
    if probe < moment:
        probe += timedelta(minutes=1)
    for _ in range(WEEK + 1):
        if is_business_hours(policy, probe):
            return probe
        probe += timedelta(minutes=1)
    raise InputError("business_hours never open")


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------

def simulate(policy, severity, team, at: datetime, ack_after=None) -> dict:
    """Who would be paged, and when, if this severity were raised at 'at'.

    'ack_after' is the number of minutes after the first page at which
    someone acknowledges; None means nobody ever does, which shows the whole
    escalation chain.
    """
    validate(policy)
    if severity not in SEVERITIES:
        raise InputError(f"severity must be one of {', '.join(SEVERITIES)}, got {severity!r}")
    if team not in policy["teams"]:
        raise InputError(f"team '{team}' is not in the paging policy (teams: {', '.join(sorted(policy['teams']))})")
    if at.tzinfo is None:
        raise InputError("'at' must state a UTC offset")

    rule = policy["severity_rules"].get(severity, {"action": "none"})
    in_hours = is_business_hours(policy, at)
    action = rule["action"]
    if action == "page" and rule.get("when", "always") == "business_hours" and not in_hours:
        action = rule.get("otherwise", "notify")
    result = {
        "severity": severity, "team": team, "at": at.isoformat(), "business_hours": in_hours,
        "action": action, "decision": "", "timeline": [],
        "acknowledged_by": None, "exhausted_at": None, "deferred_page_at": None,
    }
    team_cfg = policy["teams"][team]
    if action == "none":
        result["decision"] = f"{severity} never pages. It goes to the team queue and is handled in working hours."
    elif action == "page":
        when = "at any hour" if rule.get("when", "always") == "always" else "because it is inside business hours"
        result["decision"] = f"{severity} pages immediately, {when}."
        _run_chain(result, team_cfg, team, start=at, origin=at, ack_after=ack_after)
    else:
        first_rotation = next((s for s in team_cfg["escalation"] if s.get("rotation")), None)
        person = _person_for(team_cfg, team, first_rotation, at) if first_rotation else None
        result["timeline"].append({
            "offset_minutes": 0, "at": at.isoformat(), "channel": "notify",
            "step": "team chat", "person": person,
            "then": "no page outside business hours; the team is notified in team chat",
        })
        if rule.get("action") == "page":
            start = next_business_start(policy, at)
            result["deferred_page_at"] = start.isoformat()
            result["decision"] = (
                f"{severity} notifies outside business hours and pages when they open, at {fmt_time(start)}."
            )
            _run_chain(result, team_cfg, team, start=start, origin=at, ack_after=ack_after)
        else:
            result["decision"] = f"{severity} notifies the team and does not page."
    return result


def _person_for(team_cfg, team, step, moment):
    if step.get("person"):
        return step["person"]
    rotation = team_cfg["rotations"].get(step["rotation"])
    if rotation is None:
        raise InputError(f"team '{team}' step '{step['step']}' uses unknown rotation '{step['rotation']}'")
    return on_call(rotation, moment)


def _run_chain(result, team_cfg, team, start, origin, ack_after) -> None:
    moment = start
    for step in team_cfg["escalation"]:
        # The person is resolved when the step fires: a shift may have changed.
        person = _person_for(team_cfg, team, step, moment)
        timeout = step["ack_timeout_minutes"]
        elapsed = as_minutes(moment - start)
        entry = {
            "offset_minutes": as_minutes(moment - origin), "at": moment.isoformat(),
            "channel": "page", "step": step["step"], "person": person,
        }
        result["timeline"].append(entry)
        if person is None:
            entry["then"] = "no one on call (schedule gap): step skipped"
            continue
        if ack_after is not None and ack_after < elapsed + timeout:
            entry["then"] = f"acknowledged {ack_after} min after the first page"
            result["acknowledged_by"] = person
            return
        entry["then"] = f"waits {timeout} min for acknowledgement"
        moment += timedelta(minutes=timeout)
    result["exhausted_at"] = moment.isoformat()


def simulation_document(result) -> list:
    at = datetime.fromisoformat(result["at"])
    tz = at.tzinfo
    doc = [
        ("h1", "Paging simulation"),
        ("kv", [
            ("Severity", result["severity"]),
            ("Team", result["team"]),
            ("Raised at", f"{DAY_NAMES[at.weekday()]} {fmt_time(at)}"),
            ("Business hours", "yes" if result["business_hours"] else "no"),
            ("Decision", result["decision"]),
        ]),
    ]
    if result["timeline"]:
        rows = []
        for entry in result["timeline"]:
            moment = datetime.fromisoformat(entry["at"]).astimezone(tz)
            rows.append([
                f"+{entry['offset_minutes']} min", f"{DAY_NAMES[moment.weekday()]} {moment.strftime('%H:%M')}",
                entry["channel"], entry["step"], entry["person"] or "NO ONE", entry["then"],
            ])
        doc.append(("table", ["Offset", "Time", "Channel", "Step", "Who", "Then"], rows))
    if result["acknowledged_by"]:
        doc.append(("p", f"Acknowledged by {result['acknowledged_by']}; escalation stops."))
    elif result["exhausted_at"]:
        end = datetime.fromisoformat(result["exhausted_at"]).astimezone(tz)
        doc.append(("p", f"Chain exhausted at {DAY_NAMES[end.weekday()]} {end.strftime('%H:%M')} with no acknowledgement."))
    doc.append(("p", "Simulation only. Nobody was paged."))
    return doc


# --------------------------------------------------------------------------
# Lint
# --------------------------------------------------------------------------

def _rotation_map(rotation) -> dict:
    """person -> bytearray(WEEK) of how many of their shifts cover each local minute."""
    people: dict = {}
    for shift in rotation["shifts"]:
        cover = people.setdefault(shift["person"], bytearray(WEEK))
        start, length = _shift_span(shift)
        for day in shift["days"]:
            base = DAYS.index(day) * DAY + start
            for minute in range(base, base + length):
                cover[minute % WEEK] += 1
    return people


def _to_utc(cover: bytearray, offset: int) -> bytearray:
    shift = offset % WEEK
    return cover[shift:] + cover[:shift]


def _runs(flags) -> list:
    """[(start, end)] of consecutive true minutes; a run that wraps the week is joined."""
    runs, start = [], None
    for minute, flag in enumerate(flags):
        if flag and start is None:
            start = minute
        elif not flag and start is not None:
            runs.append((start, minute))
            start = None
    if start is not None:
        runs.append((start, WEEK))
    if len(runs) > 1 and runs[0][0] == 0 and runs[-1][1] == WEEK:
        runs = runs[1:-1] + [(runs[-1][0], runs[0][1] + WEEK)]
    return runs


def _point(minute: int) -> str:
    minute %= WEEK
    return f"{DAY_NAMES[minute // DAY]} {minute % DAY // 60:02d}:{minute % 60:02d}"


def _windows(runs) -> str:
    if runs == [(0, WEEK)]:
        return "the whole week"
    return "; ".join(f"{_point(a)} to {_point(b)}" for a, b in runs)


def _offset_label(offset: int) -> str:
    sign = "-" if offset < 0 else "+"
    return f"UTC{sign}{abs(offset) // 60:02d}:{abs(offset) % 60:02d}"


def lint(policy) -> list:
    """Return the findings for a paging policy, in a stable order."""
    validate(policy)
    findings: list[Finding] = []

    p1 = policy["severity_rules"].get("P1", {"action": "none"})
    if p1["action"] != "page" or p1.get("when", "always") != "always":
        findings.append(Finding(
            "p1-depends-on-business-hours", "error",
            "P1 does not page at any hour: its rule is "
            f"action '{p1['action']}', when '{p1.get('when', 'always')}'.",
            "Set severity_rules.P1 to action 'page', when 'always'. A P1 at night is still a P1.",
            "severity_rules.P1",
        ))
    if not policy["business_hours"].get("utc_offset"):
        findings.append(Finding(
            "missing-timezone", "error",
            "business_hours has no utc_offset; it is being read as UTC.",
            "State the offset, for example \"utc_offset\": \"+00:00\".",
            "business_hours",
        ))

    team_cover = {}  # team -> person -> UTC cover across all rotations
    for key in sorted(policy["teams"]):
        team = policy["teams"][key]
        utc_maps = {}
        for name in sorted(team["rotations"]):
            rotation = team["rotations"][name]
            where = f"teams.{key}.rotations.{name}"
            offset = _offset_of(rotation)
            if not rotation.get("utc_offset"):
                findings.append(Finding(
                    "missing-timezone", "error",
                    f"Team '{key}' rotation '{name}' has no utc_offset; its shifts are being read as UTC.",
                    "State the offset the shift times are written in, for example \"utc_offset\": \"-05:00\".",
                    where,
                ))
            local = _rotation_map(rotation)
            total = [sum(cover[m] for cover in local.values()) for m in range(WEEK)]
            gaps = _runs([count == 0 for count in total])
            if gaps:
                findings.append(Finding(
                    "schedule-gap", "error",
                    f"Team '{key}' rotation '{name}' has no one on call: {_windows(gaps)} ({_offset_label(offset)}).",
                    "Add a shift for the window or extend a neighbouring shift so the boundaries meet.",
                    where,
                ))
            overlaps = _runs([count > 1 for count in total])
            if overlaps:
                findings.append(Finding(
                    "shift-overlap", "error",
                    f"Team '{key}' rotation '{name}' has overlapping shifts: {_windows(overlaps)} ({_offset_label(offset)}).",
                    "Make the shift boundaries meet exactly. With an overlap, only the first shift listed is paged.",
                    where,
                ))
            utc_maps[name] = {person: _to_utc(cover, offset) for person, cover in local.items()}
            for person, cover in utc_maps[name].items():
                merged = team_cover.setdefault(key, {}).setdefault(person, bytearray(WEEK))
                for minute in range(WEEK):
                    if cover[minute]:
                        merged[minute] = 1

        fixed, rotating = set(), []
        for step in team["escalation"]:
            if step.get("person"):
                fixed.add(step["person"])
            elif step["rotation"] in utc_maps:
                rotating.append(utc_maps[step["rotation"]])
            else:
                findings.append(Finding(
                    "unknown-rotation", "error",
                    f"Team '{key}' step '{step['step']}' uses rotation '{step['rotation']}', which is not defined.",
                    f"Use one of: {', '.join(sorted(team['rotations'])) or 'none defined'}.",
                    f"teams.{key}.escalation",
                ))
        alone: dict = {}
        for minute in range(WEEK):
            reached = set(fixed)
            for people in rotating:
                reached.update(person for person, cover in people.items() if cover[minute])
            if len(reached) == 1:
                alone.setdefault(next(iter(reached)), bytearray(WEEK))[minute] = 1
        for person in sorted(alone):
            findings.append(Finding(
                "single-person-chain", "error",
                f"Team '{key}': every step of the escalation chain reaches only {person} "
                f"during {_windows(_runs(alone[person]))} (UTC).",
                "Escalation must reach a different person at each step. Put someone else on the next step for that window.",
                f"teams.{key}.escalation",
            ))

    keys = sorted(team_cover)
    for index, first in enumerate(keys):
        for second in keys[index + 1:]:
            for person in sorted(set(team_cover[first]) & set(team_cover[second])):
                a, b = team_cover[first][person], team_cover[second][person]
                both = _runs([a[m] and b[m] for m in range(WEEK)])
                if both:
                    findings.append(Finding(
                        "double-duty", "error",
                        f"{person} is on call for '{first}' and '{second}' at the same time: {_windows(both)} (UTC).",
                        "One person cannot answer two pages at once. Move one of the shifts to someone else.",
                        "teams",
                    ))
    return findings


def lint_document(findings) -> list:
    errors = sum(1 for f in findings if f.level == "error")
    verdict = "clean" if not findings else f"{len(findings)} finding{'' if len(findings) == 1 else 's'}, {errors} blocking"
    doc = [("h1", "Paging policy lint"), ("kv", [("Result", verdict)])]
    if findings:
        doc.append(("findings", findings))
    else:
        doc.append(("p", "No schedule gaps, overlaps, double duty, single-person chains, missing timezones "
                         "or P1 paths that depend on business hours."))
    return doc
