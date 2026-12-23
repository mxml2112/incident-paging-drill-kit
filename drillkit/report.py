"""Drill report: Markdown, plain text, and one self-contained HTML page.

The HTML has no external resources: inline CSS, no scripts, no fonts or
images to fetch. It follows the reader's light or dark preference. Output is
deterministic (no generation timestamp), so committed reports can be compared
byte for byte in tests.
"""

from __future__ import annotations

import math
from datetime import datetime
from html import escape

from .common import fmt_minutes, fmt_time

# (finding key, why it is on the list, what to change). Order is the order of the list.
FIX_RULES = [
    ("metric:declare",
     "Severity was declared late ({value} against a target of {target} min).",
     "Keep the severity criteria one click from the helpdesk and run 'classify' on the first facts "
     "instead of debating the level."),
    ("deviation:severity-below-criteria",
     "The declared severity was lower than the written criteria gave for the facts known at the time.",
     "When the criteria and instinct disagree, the criteria win until someone writes down why. "
     "With a fact unknown, handle the incident as the higher candidate and ask the open question first."),
    ("deviation:severity-changed-without-note",
     "The severity changed with no note.",
     "Make the note mandatory in the severity change step: one line naming the fact that changed."),
    ("deviation:page-before-readiness",
     "A page went out before the readiness check passed.",
     "Run 'ready' before every page. The two minutes it takes cost less than a page "
     "the on-call engineer cannot act on."),
    ("deviation:paged-wrong-team",
     "The first page went to a team that does not own the service.",
     "Put the service-to-team table in the paging runbook and take the team from the readiness check, "
     "not from memory."),
    ("metric:page",
     "The owning team was paged late ({value} against a target of {target} min).",
     "Rehearse the path from declaration to page: readiness check, then page. Nothing else belongs between them."),
    ("metric:acknowledge",
     "The page was acknowledged late ({value} against a target of {target} min).",
     "Review the acknowledgement timeout and the handover with the owning team, and confirm that pages "
     "reach a device that wakes the primary."),
    ("metric:first_update",
     "The first customer update was late ({value} against a target of {target} min).",
     "Send the initial update from the template as soon as the page is out. It needs no cause, "
     "only what is known and when the next update comes."),
    ("metric:cadence",
     "The update cadence was missed (longest gap {value} against a cadence of {target} min).",
     "Name one communications owner at declaration and set a timer for the cadence. "
     "An update that says 'no change' still counts."),
    ("metric:status_page",
     "The status page was updated late or not at all ({value} against a target of {target} min).",
     "Add the status page to the communications owner's checklist, next to the first customer update."),
]
NOTHING_TO_FIX = (
    "Nothing to fix from this drill. Make the next one harder: run it outside business hours, "
    "or hold back one fact the criteria need."
)


def fixes(result) -> list:
    """The 'what to fix before the next drill' list, derived by fixed rules."""
    active = {}
    for metric in result["metrics"]:
        if metric["status"] in ("missed", "not done"):
            value = "never done" if metric["minutes"] is None else fmt_minutes(metric["minutes"])
            active[f"metric:{metric['key']}"] = {"value": value, "target": metric["target_minutes"]}
    for deviation in result["deviations"]:
        active.setdefault(f"deviation:{deviation['code']}", {})
    return [
        {"finding": key, "because": because.format(**active[key]), "fix": fix}
        for key, because, fix in FIX_RULES if key in active
    ]


def _clock(iso: str, tz) -> str:
    return datetime.fromisoformat(iso).astimezone(tz).strftime("%H:%M")


def _headline(result) -> str:
    summary = result["summary"]
    return (f"{summary['result']}: {summary['targets_met']} of {summary['targets_total']} targets met, "
            f"{summary['deviations']} deviation{'s' if summary['deviations'] != 1 else ''}")


def _target(metric) -> str:
    return "not scored" if metric["target_minutes"] is None else f"{metric['target_minutes']} min"


def document(result) -> list:
    """Blocks for the text and Markdown renderers."""
    start = datetime.fromisoformat(result["started_at"])
    doc = [("h1", f"Drill report: {result['title']}")]
    if result["description"]:
        doc.append(("p", result["description"]))
    facts = [
        ("Drill", result["id"]),
        ("Started", fmt_time(start)),
        ("Owning team", result["team"]),
        ("Severity declared", result["severity"]),
        ("Severity by the criteria", result["criteria_proposal"]),
        ("Result", _headline(result)),
    ]
    facts += [(role.replace("_", " ").capitalize(), person) for role, person in result["roles"].items()]
    doc.append(("kv", facts))
    doc.append(("h2", "Scorecard"))
    doc.append(("table", ["Measure", "Result", "Target", "Status"], [
        [m["label"], fmt_minutes(m["minutes"]), _target(m), m["status"]] for m in result["metrics"]
    ]))
    doc.append(("h2", "Deviations from the runbook"))
    if result["deviations"]:
        doc.append(("list", [f"+{d['minutes']} min, {d['code']}: {d['message']}" for d in result["deviations"]]))
    else:
        doc.append(("p", "None."))
    doc.append(("h2", "What to fix before the next drill"))
    items = fixes(result)
    doc.append(("list", [f"{item['because']} {item['fix']}" for item in items] if items else [NOTHING_TO_FIX]))
    doc.append(("h2", "Timeline"))
    doc.append(("table", ["Offset", "Time", "Who", "What", "Deviation"], [
        [f"+{e['minutes']} min", _clock(e["at"], start.tzinfo), e["actor"], e["text"], ", ".join(e["deviations"])]
        for e in result["timeline"]
    ]))
    doc.append(("p", "Scored against the targets written in the paging policy. The report measures the process, not the people."))
    return doc


# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------

CSS = """
:root{--bg:#f6f6f3;--card:#ffffff;--ink:#1b1e23;--muted:#5d6570;--line:#dcdfe4;--track:#eceef1;
--ok:#18794e;--ok-bg:#e3f3ea;--bad:#b3261e;--bad-bg:#fbe6e4;--info:#4a5563;--info-bg:#e9ecf0;
--accent:#2f56c8;--policy:#8a5a00}
@media (prefers-color-scheme:dark){:root{--bg:#101316;--card:#191e24;--ink:#e7e9ec;--muted:#9aa3ae;
--line:#2c333c;--track:#232a32;--ok:#55c592;--ok-bg:#15332a;--bad:#ff8f84;--bad-bg:#40201e;
--info:#b3bcc7;--info-bg:#262d36;--accent:#8eabff;--policy:#e0b25a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:32px 20px 56px}
h1{font-size:26px;line-height:1.25;margin:0 0 6px}
h2{font-size:17px;margin:0 0 14px}
p{margin:0 0 10px}
.muted{color:var(--muted)}
.meta{display:flex;flex-wrap:wrap;gap:6px 22px;color:var(--muted);font-size:14px;margin:10px 0 0}
.meta b{color:var(--ink);font-weight:600}
.verdict{display:inline-block;margin-top:16px;padding:8px 14px;border-radius:8px;font-weight:600}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin-top:18px}
.badge{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.met{color:var(--ok);background:var(--ok-bg)}
.missed,.notdone{color:var(--bad);background:var(--bad-bg)}
.info{color:var(--info);background:var(--info-bg)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.card{border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card .label{font-size:13px;color:var(--muted);min-height:38px}
.card .value{font-size:26px;font-weight:650;line-height:1.2;margin:2px 0}
.card .target{font-size:13px;color:var(--muted);margin-bottom:6px}
.lane{display:grid;grid-template-columns:210px 1fr 200px;gap:14px;align-items:center;padding:7px 0}
.lane-label{font-size:13.5px}
.lane-value{font-size:13px;color:var(--muted);text-align:right}
.lane-value b{color:var(--ink)}
.track{position:relative;height:18px;background:var(--track);border-radius:4px}
.bar{position:absolute;top:3px;height:12px;border-radius:3px;min-width:3px}
.bar.b-met{background:var(--ok)}.bar.b-missed{background:var(--bad)}.bar.b-info{background:var(--info)}
.tick{position:absolute;top:-3px;width:2px;height:24px;background:var(--ink)}
.dot{position:absolute;top:3px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:var(--accent);border:2px solid var(--card)}
.dot.end{background:var(--info);border-radius:2px}
.seg{position:absolute;top:7px;height:4px}
.seg.b-met{background:var(--ok)}.seg.b-missed{background:var(--bad)}
.axis{position:relative;height:20px;font-size:12px;color:var(--muted)}
.axis span{position:absolute;transform:translateX(-50%)}
.axis span:first-child{transform:none}.axis span:last-child{transform:translateX(-100%)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:12.5px;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;vertical-align:middle;margin-right:6px}
.k-bar{width:22px;height:10px;border-radius:3px;background:var(--ok)}
.k-bad{width:22px;height:10px;border-radius:3px;background:var(--bad)}
.k-tick{width:2px;height:16px;background:var(--ink)}
.k-dot{width:10px;height:10px;border-radius:50%;background:var(--accent)}
ul.plain,ol.plain{margin:0;padding-left:20px}
ul.plain li,ol.plain li{margin-bottom:9px}
code{font:12.5px ui-monospace,SFMono-Regular,Consolas,monospace;background:var(--track);padding:1px 6px;border-radius:4px}
.events{list-style:none;margin:0;padding:0}
.events li{display:grid;grid-template-columns:76px 50px 16px 1fr;gap:10px;padding:8px 0;border-top:1px solid var(--line);align-items:start}
.events li:first-child{border-top:0}
.events .off{font-weight:600;font-variant-numeric:tabular-nums}
.events .clock{color:var(--muted);font-variant-numeric:tabular-nums}
.mark{width:12px;height:12px;border-radius:50%;margin-top:5px;background:var(--accent)}
.mark.inject{background:transparent;border:2px solid var(--muted)}
.mark.policy{background:var(--policy);border-radius:2px}
.mark.flagged{background:var(--bad)}
.who{font-weight:600}
.chip{display:inline-block;margin:3px 6px 0 0;padding:0 8px;border-radius:4px;font-size:12px;color:var(--bad);background:var(--bad-bg)}
footer{margin-top:22px;font-size:13px;color:var(--muted)}
@media (max-width:760px){.lane{grid-template-columns:1fr;gap:4px}.lane-value{text-align:left}
.events li{grid-template-columns:64px 44px 14px 1fr}}
"""


def _badge(status: str) -> str:
    css = {"met": "met", "missed": "missed", "not done": "notdone"}.get(status, "info")
    return f'<span class="badge {css}">{escape(status)}</span>'


def _pct(value, axis) -> str:
    return f"{max(0.0, min(100.0, value / axis * 100)):.2f}%"


def _axis(result) -> tuple:
    extent = max([e["minutes"] for e in result["timeline"]] + [
        m["from_minutes"] + max(m["minutes"] or 0, m["target_minutes"] or 0) for m in result["metrics"]
    ] + [10])
    step = 10 if extent <= 60 else 15 if extent <= 120 else 30 if extent <= 300 else 60
    return math.ceil(extent / step) * step, step


def _lanes(result) -> str:
    axis, step = _axis(result)
    grid = f'style="background-image:linear-gradient(to right,var(--line) 1px,transparent 1px);background-size:{step / axis * 100:.4f}% 100%"'
    resolve = next(m for m in result["metrics"] if m["key"] == "resolve")["minutes"]
    rows = []
    for metric in result["metrics"]:
        value, target, start = metric["minutes"], metric["target_minutes"], metric["from_minutes"]
        tone = "b-missed" if metric["status"] == "missed" else "b-met" if metric["status"] == "met" else "b-info"
        marks = []
        if metric["key"] == "cadence":
            points = [u for u in result["update_minutes"] if resolve is None or u <= resolve]
            ends = points + ([resolve] if resolve is not None and points else [])
            for a, b in zip(ends, ends[1:]):
                seg = "b-missed" if target is not None and b - a > target else "b-met"
                marks.append(f'<div class="seg {seg}" style="left:{_pct(a, axis)};width:{_pct(b - a, axis)}"></div>')
            marks += [f'<div class="dot" style="left:{_pct(p, axis)}" title="customer update at +{p} min"></div>' for p in points]
            if resolve is not None and points:
                marks.append(f'<div class="dot end" style="left:{_pct(resolve, axis)}" title="resolved at +{resolve} min"></div>')
        else:
            if value is not None:
                marks.append(f'<div class="bar {tone}" style="left:{_pct(start, axis)};width:{_pct(value, axis)}"></div>')
            if target is not None:
                marks.append(f'<div class="tick" style="left:{_pct(start + target, axis)}" title="target {target} min"></div>')
        shown = fmt_minutes(value) if value is not None else "-"
        goal = f"target {target}" if target is not None else "not scored"
        rows.append(
            f'<div class="lane"><div class="lane-label">{escape(metric["label"])}</div>'
            f'<div class="track" {grid}>{"".join(marks)}</div>'
            f'<div class="lane-value"><b>{shown}</b> / {goal} {_badge(metric["status"])}</div></div>'
        )
    ticks = "".join(f'<span style="left:{_pct(t, axis)}">+{t}</span>' for t in range(0, axis + 1, step))
    rows.append(f'<div class="lane"><div></div><div class="axis">{ticks}</div><div class="lane-value">minutes from first inject</div></div>')
    legend = (
        '<div class="legend"><span><i class="k-bar"></i>measured, within target</span>'
        '<span><i class="k-bad"></i>measured, over target</span>'
        '<span><i class="k-tick"></i>target</span>'
        '<span><i class="k-dot"></i>customer update</span></div>'
    )
    return "".join(rows) + legend


def to_html(result) -> str:
    start = datetime.fromisoformat(result["started_at"])
    summary = result["summary"]
    verdict_css = "met" if summary["result"] == "pass" else "missed"

    cards = "".join(
        f'<div class="card"><div class="label">{escape(m["label"])}</div>'
        f'<div class="value">{fmt_minutes(m["minutes"]) if m["minutes"] is not None else "-"}</div>'
        f'<div class="target">{"target " + _target(m) if m["target_minutes"] is not None else "not scored"}</div>'
        f'{_badge(m["status"])}</div>'
        for m in result["metrics"]
    )
    if result["deviations"]:
        deviations = '<ul class="plain">' + "".join(
            f'<li><b>+{d["minutes"]} min</b> <code>{escape(d["code"])}</code> {escape(d["message"])}</li>'
            for d in result["deviations"]
        ) + "</ul>"
    else:
        deviations = '<p class="muted">None. Every recorded step followed the runbook.</p>'
    items = fixes(result)
    if items:
        fix_list = '<ol class="plain">' + "".join(
            f'<li><b>{escape(item["because"])}</b> {escape(item["fix"])}</li>' for item in items
        ) + "</ol>"
    else:
        fix_list = f"<p>{escape(NOTHING_TO_FIX)}</p>"
    events = "".join(
        '<li><span class="off">+{m} min</span><span class="clock">{clock}</span>'
        '<span class="mark {kind}{flag}"></span><div><span class="who">{who}</span> {text}{chips}</div></li>'.format(
            m=e["minutes"], clock=_clock(e["at"], start.tzinfo), kind=escape(e["kind"]),
            flag=" flagged" if e["deviations"] else "", who=escape(e["actor"]), text=escape(e["text"]),
            chips=("<div>" + "".join(f'<span class="chip">{escape(c)}</span>' for c in e["deviations"]) + "</div>")
            if e["deviations"] else "",
        )
        for e in result["timeline"]
    )
    roles = "".join(
        f'<span>{escape(role.replace("_", " ").capitalize())} <b>{escape(person)}</b></span>'
        for role, person in result["roles"].items()
    )
    description = f'<p class="muted">{escape(result["description"])}</p>' if result["description"] else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Drill report: {escape(result["title"])}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<header>
<p class="muted">Incident paging drill report</p>
<h1>{escape(result["title"])}</h1>
{description}
<div class="meta">
<span>Drill <b>{escape(result["id"])}</b></span>
<span>Started <b>{escape(fmt_time(start))}</b></span>
<span>Owning team <b>{escape(result["team"])}</b></span>
<span>Declared <b>{escape(result["severity"])}</b></span>
<span>By the criteria <b>{escape(result["criteria_proposal"])}</b></span>
{roles}
</div>
<div class="verdict {verdict_css}">{escape(_headline(result))}</div>
</header>
<section>
<h2>Scorecard against written targets</h2>
<div class="cards">{cards}</div>
</section>
<section>
<h2>Where the time went</h2>
{_lanes(result)}
</section>
<section>
<h2>Deviations from the runbook</h2>
{deviations}
</section>
<section>
<h2>What to fix before the next drill</h2>
{fix_list}
</section>
<section>
<h2>Timeline</h2>
<ul class="events">{events}</ul>
<div class="legend"><span><i class="mark inject" style="margin:0 6px 0 0"></i>inject from the facilitator</span>
<span><i class="mark" style="margin:0 6px 0 0"></i>action by a participant</span>
<span><i class="mark flagged" style="margin:0 6px 0 0"></i>action with a deviation</span>
<span><i class="mark policy" style="margin:0 6px 0 0"></i>what the paging policy does</span></div>
</section>
<footer>Synthetic drill with a fictional company and fictional people. Scored against the targets in the
paging policy; the report measures the process, not the people. Generated by drillkit, standard library only.</footer>
</main>
</body>
</html>
"""
