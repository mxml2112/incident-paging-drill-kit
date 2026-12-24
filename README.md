# Incident Paging Drill Kit

Everything a support team needs to make major-incident paging boring: severity
criteria written as data that a machine can apply, a readiness check that stops
a page with missing information, a simulator and linter for the paging policy,
and a drill runner that rehearses a scenario and scores it against targets the
team wrote down beforehand. Python standard library only, no network, no
accounts.

> This is a synthetic, independent portfolio project. The company ("Northfield"),
> its customers, its people and all data are fictional. It is not a product and
> not an implementation for any employer.

**[Open a sample drill report](https://mxml2112.github.io/incident-paging-drill-kit/)**

![Drill report: scorecard and time chart of the sample scenario](docs/img/drill-report.png)

## Why it exists

The first real P1 is the worst moment to discover that:

- nobody agrees on what makes something a P1, so ten minutes go to debating it;
- the escalation is missing the one field the on-call engineer needs;
- the on-call schedule has a gap on Saturday night;
- the first customer update takes forty minutes because nobody owned it.

All four are findable on a quiet Tuesday. This kit finds them with plain files
and deterministic checks, and then lets the team rehearse.

## What is in it

| Part | Command | What it does |
| --- | --- | --- |
| Severity criteria | `classify` | Applies P1-P4 criteria, defined as data over observable facts, to an incident record. Returns the proposed level, the criteria that matched and, when it cannot decide, exactly which unknown facts would settle it. |
| Readiness check | `ready` | Checks the record before anyone is paged: required fields per severity, vague language, timestamps without a timezone, an owning team that is not in the policy, personal data in fields that reach the pager. Prepares the pager text. Exit 1 if not ready. |
| Paging simulator | `simulate` | Shows the ordered timeline of who the policy would page and when, for a severity, team and moment. |
| Policy linter | `lint-policy` | Finds schedule gaps, overlapping shifts, a person on call for two teams at once, chains that reach a single person, missing timezones, and a P1 path that depends on business hours. |
| Drill runner | `drill` | Replays a scripted scenario (injected facts and recorded actions), measures the intervals, scores them against the targets in the policy and lists deviations from the runbook. Markdown, JSON or a self-contained HTML report. |
| Status updates | `render-update` | Fills customer and internal templates (initial, ongoing, resolved) from the record. Refuses to render with an unfilled placeholder, or with a root cause before the incident is resolved. |
| Runbook | [`runbook/`](runbook/) | The human documents the code enforces: [severity criteria](runbook/SEVERITY_CRITERIA.md) (generated from the config), [paging runbook](runbook/PAGING_RUNBOOK.md), [drill guide](runbook/DRILL_GUIDE.md). |

Every command takes `--format text|json|markdown` (`drill` adds `html`) and
`--output FILE`, and exits with 0 (nothing to act on), 1 (findings) or 2
(unusable input).

## Quick start

Python 3.11 or newer. Nothing to install.

```
git clone https://github.com/mxml2112/incident-paging-drill-kit.git
cd incident-paging-drill-kit
python -m unittest discover -s tests
```

Classify an incident where one fact is still unknown:

```
python -m drillkit classify examples/incidents/inc-003-ambiguous.json --criteria examples/severity.json
```

```
Proposed severity: undecided
Why:               Cannot decide between P1 and P2 until 'workaround' is known.
Until then:        handle as P1, the most severe candidate
```

Check a record that is not fit to page with:

```
python -m drillkit ready examples/incidents/inc-002-not-ready.json --policy examples/policy.json
```

```
Result:            NOT READY (10 errors, 1 warning)

[ERROR] no-observable-symptom (summary)
    The summary says 'not working' without an observable symptom.
    Fix: Say what a responder would see: the error text, the status code, the step that fails.
...
```

See who a P1 reaches at 02:30 on a Tuesday if nobody answers:

```
python -m drillkit simulate --policy examples/policy.json --severity P1 --team platform --at 2026-03-10T02:30:00+00:00
```

```
Offset   Time       Channel  Step       Who        Then
-------  ---------  -------  ---------  ---------  --------------------------------
+0 min   Tue 02:30  page     primary    Hobbes W.  waits 5 min for acknowledgement
+5 min   Tue 02:35  page     secondary  Linus V.   waits 10 min for acknowledgement
+15 min  Tue 02:45  page     manager    Velma D.   waits 15 min for acknowledgement
```

Lint a policy with two planted flaws:

```
python -m drillkit lint-policy examples/policy-flawed.json
```

```
[ERROR] schedule-gap (teams.platform.rotations.primary)
    Team 'platform' rotation 'primary' has no one on call: Sat 20:00 to Sun 08:00; Sun 20:00 to Mon 08:00 (UTC+00:00).
[ERROR] double-duty (teams)
    Hobbes W. is on call for 'integrations' and 'platform' at the same time: Fri 05:00 to Mon 05:00 (UTC).
```

Score a drill and write the HTML report:

```
python -m drillkit drill examples/drills/drill-mistakes.json --policy examples/policy.json --criteria examples/severity.json --format html --output report.html
```

Render the first customer update:

```
python -m drillkit render-update examples/incidents/inc-001-ready.json --stage initial
```

## The first 30 minutes

```mermaid
flowchart TD
    A[Detect: alert or helpdesk ticket] --> B[Write down the observable facts]
    B --> C{classify}
    C -- undecided --> D[Handle as the higher candidate<br/>and ask the open question]
    D --> E
    C -- proposal --> E[Human declares the severity<br/>target: 10 min]
    E --> F{ready}
    F -- not ready --> G[Fix the record]
    G --> F
    F -- ready --> H[Human sends the page<br/>target: 15 min]
    H --> I[On-call acknowledges<br/>target: 5 min, else the policy escalates]
    I --> J[First customer update from the template<br/>target: 30 min]
    J --> K[Update on the cadence until resolved<br/>every 30 min for P1]
    K --> L[Resolved update with cause and prevention]
```

The diamonds are the tool. Every rectangle that changes something in the
world is a person. The full procedure is in
[runbook/PAGING_RUNBOOK.md](runbook/PAGING_RUNBOOK.md).

## Severity levels

Summary of [runbook/SEVERITY_CRITERIA.md](runbook/SEVERITY_CRITERIA.md), which
is generated from [examples/severity.json](examples/severity.json) and checked
by a test so the document cannot drift from the config.

| Level | Applies when (production unless stated) | Paging |
| --- | --- | --- |
| P1 Critical | A safety or regulatory obligation cannot be met; customer data is lost or exposed; a function is unavailable for all customers; a function is unavailable for one whole customer with no workaround | Pages immediately, at any hour |
| P2 High | A function is degraded for all customers; unavailable for one customer with a workaround; degraded for one customer with no workaround | Pages in business hours; notifies in team chat outside them and pages when they open |
| P3 Normal | Unavailable or degraded for some users; degraded for one customer with a workaround; a non-production environment is unavailable | Never pages |
| P4 Low | Everything else | Never pages |

## Sample drill scorecard

Scenario [`drill-mistakes.json`](examples/drills/drill-mistakes.json): on a
Saturday evening one customer cannot submit orders through the API. The
incident lead declares P2, pages the wrong team without a readiness check,
corrects the severity without a note, and the second customer update slips.
Numbers from the actual run
([Markdown](examples/output/drill-mistakes.md), [HTML](examples/output/drill-mistakes.html)):

| Measure | Result | Target | Status |
| --- | --- | --- | --- |
| Time to declare severity | 9 min | 10 min | met |
| Time to page the owning team | 31 min | 15 min | missed |
| Time to acknowledge | 8 min | 5 min | missed |
| Time to first customer update | 47 min | 30 min | missed |
| Longest gap between customer updates | 41 min | 30 min | missed |
| Time to status page update | - | not scored | not recorded |
| Time to resolve | 92 min | not scored | info |

Result: 1 of 5 targets met, 5 deviations (`severity-below-criteria`,
`page-before-readiness`, `paged-wrong-team`, `severity-changed-without-note`,
`update-gap`). The clean scenario,
[`drill-clean.json`](examples/drills/drill-clean.json), meets 5 of 5 with no
deviations ([report](examples/output/drill-clean.md)).

## Design decisions

- **Criteria as data.** Severity rules live in a JSON file of observable facts
  with closed value sets, not in code and not in a wiki page. The same file
  drives the classifier and generates the human document. An unknown fact is a
  first-class answer: the classifier evaluates every way the unknowns could
  turn out and names only the facts that would change the result.
- **The human pages.** The kit classifies, checks, simulates and prepares
  text. It never declares a severity, sends a page or sends an update. It has
  no network code at all, so this is a property of the design, not a setting.
- **Deterministic checks.** Every check is a fixed rule with a named finding
  and a fix hint. The same input gives the same output, byte for byte, which is
  what lets the example outputs be committed and compared in tests.
- **Drills scored against written targets.** Targets live in the paging
  policy, agreed before the drill. The report measures intervals against them;
  it does not grade on impressions.
- **Blameless debrief.** The report lists deviations from the runbook and what
  to change in the process, derived by fixed rules. It attaches deviations to
  steps, never to a verdict on a person. The
  [drill guide](runbook/DRILL_GUIDE.md) describes how to run the debrief.
- **Refuse rather than guess.** A status update with an unfilled placeholder,
  or with a cause before resolution, is not rendered. A timestamp without a
  UTC offset is an error, not an assumption.

## Reproduce the examples

Every file in [`examples/output/`](examples/output/) is the output of one
command below. `python tools/regenerate_examples.py` rewrites them all, and a
golden test fails if any committed file differs from what the CLI prints. The
exit code is shown after each command.

```
python -m drillkit classify examples/incidents/inc-001-ready.json --criteria examples/severity.json                    # 0
python -m drillkit classify examples/incidents/inc-003-ambiguous.json --criteria examples/severity.json                # 1
python -m drillkit classify examples/incidents/inc-003-ambiguous.json --criteria examples/severity.json --format json  # 1

python -m drillkit ready examples/incidents/inc-001-ready.json --policy examples/policy.json                           # 0
python -m drillkit ready examples/incidents/inc-002-not-ready.json --policy examples/policy.json                       # 1
python -m drillkit ready examples/incidents/inc-002-not-ready.json --policy examples/policy.json --format markdown     # 1

python -m drillkit simulate --policy examples/policy.json --severity P1 --team platform --at 2026-03-10T02:30:00+00:00
python -m drillkit simulate --policy examples/policy.json --severity P2 --team integrations --at 2026-03-14T21:40:00+00:00
python -m drillkit simulate --policy examples/policy.json --severity P2 --team integrations --at 2026-03-10T09:15:00-05:00 --ack-after 7

python -m drillkit lint-policy examples/policy-flawed.json                                                             # 1
python -m drillkit lint-policy examples/policy.json                                                                    # 0

python -m drillkit drill examples/drills/drill-clean.json --policy examples/policy.json --criteria examples/severity.json --format markdown     # 0
python -m drillkit drill examples/drills/drill-clean.json --policy examples/policy.json --criteria examples/severity.json --format html         # 0
python -m drillkit drill examples/drills/drill-mistakes.json --policy examples/policy.json --criteria examples/severity.json --format markdown  # 1
python -m drillkit drill examples/drills/drill-mistakes.json --policy examples/policy.json --criteria examples/severity.json --format html      # 1
python -m drillkit drill examples/drills/drill-mistakes.json --policy examples/policy.json --criteria examples/severity.json --format json      # 1

python -m drillkit render-update examples/incidents/inc-001-ready.json --stage initial
python -m drillkit render-update examples/incidents/inc-001-ready.json --stage initial --audience internal
python -m drillkit render-update examples/incidents/inc-001-ready.json --stage ongoing
python -m drillkit render-update examples/incidents/inc-001-resolved.json --stage resolved

python -m drillkit criteria-doc examples/severity.json
```

The commands print to the terminal; add `--output FILE` to write a file as
UTF-8 with LF line endings on any platform. `docs/index.html` is a copy of
`examples/output/drill-mistakes.html`.

## Repository layout

```
drillkit/            the package: severity, readiness, policy, drill, comms, report, cli
drillkit/templates/  customer and internal update templates
runbook/             severity criteria (generated), paging runbook, drill guide
examples/            severity config, two policies, incident records, drill scenarios
examples/output/     every generated output, covered by the golden test
docs/                static demo page: the sample drill report
tests/               unittest suite
tools/               regenerate_examples.py
```

## Limitations

- Timezones are fixed UTC offsets, not named zones, to stay on the standard
  library on every platform. A daylight saving change is a manual edit to the
  policy.
- Schedules are one repeating week. Overrides, holidays and swaps are not
  modelled. Business hours must start and end on the same day; a support desk
  whose day crosses midnight in the policy's offset has to pick another offset.
- The classifier tries every combination of the unknown facts that the rules
  read. That is instant for the handful of facts in the example and grows
  quickly with more: criteria with dozens of facts would need a smarter search.
- The linter checks who is reachable at each instant, not sequences. Where
  primary and secondary swap at a handover, a chain that starts just before
  the boundary can reach the same person twice in a row; the simulator shows
  it, the linter does not flag it.
- Vague-language and personal-data detection are pattern lists for English
  text. They catch the common cases and will miss others; they are a prompt
  for the human, not a guarantee.
- A drill is scored from a recorded script. The kit does not capture actions
  live and does not connect to an on-call paging tool, helpdesk, team chat or
  status page.
- The severity criteria and targets in `examples/` are illustrations. A real
  team has to write its own; that conversation is most of the value.

## License

MIT. See [LICENSE](LICENSE).
