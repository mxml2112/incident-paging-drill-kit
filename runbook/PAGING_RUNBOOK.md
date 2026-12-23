# Paging runbook: the first 30 minutes

This is the human procedure. The kit enforces the parts a machine can check;
everything that needs judgement stays with a person.

**The rule that does not bend: a human sends the page.** The tool classifies,
checks and prepares the text. It never pages, never declares a severity and
never sends an update.

## Roles

| Role | Who | Does |
| --- | --- | --- |
| Incident lead | The support engineer who picks up the incident | Declares the severity, runs the readiness check, sends the page, owns the timeline |
| Communications owner | Named by the incident lead at declaration (may be the same person) | Sends customer and internal updates on the cadence, updates the status page |
| On-call engineer | Whoever the paging policy reaches in the owning team | Acknowledges, investigates, reports state to the incident lead |
| Manager on the chain | Last step of the escalation chain | Is paged only if nobody acknowledges; finds a responder |

## Minute by minute

| When | Who | What | Tool support |
| --- | --- | --- | --- |
| 0 | Incident lead | Write down the observable facts: environment, scope, impact, workaround, data risk, safety or regulatory impact. Unknown is an allowed answer. | Incident record (JSON) |
| by 10 | Incident lead | Declare the severity. If a fact is unknown and it changes the level, handle the incident as the more severe candidate and ask the open question first. | `python -m drillkit classify` |
| before paging | Incident lead | Run the readiness check. Fix every error. Do not page with a record that fails. | `python -m drillkit ready` |
| by 15 | Incident lead | Send the page to the owning team in the on-call paging tool, using the prepared pager text. P2 outside business hours: post in team chat instead; it pages when business hours open. | Pager text from `ready`; expected chain from `simulate` |
| +5 after the page | On-call engineer | Acknowledge. If the primary does not, the policy escalates to the secondary, then to the manager. | `python -m drillkit simulate` |
| by 30 | Communications owner | Send the first customer update from the template. It states what is known and when the next update comes. It does not state a cause. | `python -m drillkit render-update --stage initial` |
| every 30 (P1) or 60 (P2) | Communications owner | Send the next update even if nothing changed. | `--stage ongoing` |
| at resolution | Incident lead, then communications owner | Confirm with the customer, mark the record resolved, send the resolved update with cause and preventive actions. | `--stage resolved` |

## Which team owns what

| Service | Owning team (policy key) |
| --- | --- |
| Sign-in, scheduled jobs, exports, core application | `platform` |
| Public API, order intake, partner connectors | `integrations` |

Take the team from this table and let the readiness check confirm that it
exists in the paging policy. Do not page from memory.

## Rules

1. Facts before level. The severity comes from the criteria in
   [SEVERITY_CRITERIA.md](SEVERITY_CRITERIA.md), not from the tone of the request.
2. Readiness before page. A page that says "portal not working, urgent" wakes
   someone who then has to ask the questions the record should have answered.
3. A severity change carries a note naming the fact that changed.
4. No cause in an update before the incident is resolved. Working theories go
   in the record's `hypothesis` field, which no template can use.
5. No personal data in pager fields. Pages reach phones and lock screens.
6. Every timestamp states its UTC offset.
7. P3 and P4 never page. If it feels like it should page, re-check the facts,
   not the policy.

## After the incident

Within five working days the incident lead schedules a blameless review. The
drill debrief format in [DRILL_GUIDE.md](DRILL_GUIDE.md) works for real
incidents too.
