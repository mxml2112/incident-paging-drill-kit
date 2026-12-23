# Drill report: Order submissions rejected for MXML Presto Company

Saturday evening drill. One customer cannot submit orders through the API and, as it turns out, has no manual alternative. The owning team is Integrations, which works five hours behind the support desk.

- **Drill:** DRILL-2026-02
- **Started:** 2026-03-14 21:40 UTC+00:00
- **Owning team:** integrations
- **Severity declared:** P1
- **Severity by the criteria:** P1
- **Result:** needs work: 1 of 5 targets met, 5 deviations
- **Facilitator:** Velma D.
- **Incident lead:** Lucy V.
- **Communications:** Lucy V.

## Scorecard

| Measure | Result | Target | Status |
| --- | --- | --- | --- |
| Time to declare severity | 9 min | 10 min | met |
| Time to page the owning team | 31 min | 15 min | missed |
| Time to acknowledge | 8 min | 5 min | missed |
| Time to first customer update | 47 min | 30 min | missed |
| Longest gap between customer updates | 41 min | 30 min | missed |
| Time to status page update | - | not scored | not recorded |
| Time to resolve | 92 min | not scored | info |

## Deviations from the runbook

- +9 min, severity-below-criteria: Declared P2 at +9 min, but from the facts known at that time the criteria propose P1.
- +14 min, page-before-readiness: Page sent to 'platform' at +14 min before the readiness check passed.
- +14 min, paged-wrong-team: Paged 'platform' at +14 min; the owning team is 'integrations'.
- +24 min, severity-changed-without-note: Severity changed from P2 to P1 at +24 min with no note saying which fact changed.
- +88 min, update-gap: No customer update between +47 and +88 min (41 min; the cadence is 30 min).

## What to fix before the next drill

- The declared severity was lower than the written criteria gave for the facts known at the time. When the criteria and instinct disagree, the criteria win until someone writes down why. With a fact unknown, handle the incident as the higher candidate and ask the open question first.
- The severity changed with no note. Make the note mandatory in the severity change step: one line naming the fact that changed.
- A page went out before the readiness check passed. Run 'ready' before every page. The two minutes it takes cost less than a page the on-call engineer cannot act on.
- The first page went to a team that does not own the service. Put the service-to-team table in the paging runbook and take the team from the readiness check, not from memory.
- The owning team was paged late (31 min against a target of 15 min). Rehearse the path from declaration to page: readiness check, then page. Nothing else belongs between them.
- The page was acknowledged late (8 min against a target of 5 min). Review the acknowledgement timeout and the handover with the owning team, and confirm that pages reach a device that wakes the primary.
- The first customer update was late (47 min against a target of 30 min). Send the initial update from the template as soon as the page is out. It needs no cause, only what is known and when the next update comes.
- The update cadence was missed (longest gap 41 min against a cadence of 30 min). Name one communications owner at declaration and set a timer for the cadence. An update that says 'no change' still counts.

## Timeline

| Offset | Time | Who | What | Deviation |
| --- | --- | --- | --- | --- |
| +0 min | 21:40 | Facilitator | Helpdesk ticket from MXML Presto Company: every order submitted through the API in production is rejected with "schema version not supported". |  |
| +6 min | 21:46 | Facilitator | The customer answers the open question: there is no manual order entry for this account, so there is no workaround. No data is lost and no safety obligation is affected. |  |
| +9 min | 21:49 | Lucy V. | Declared P2. Only one customer is affected. | severity-below-criteria |
| +14 min | 21:54 | Lucy V. | Paged team 'platform'. | page-before-readiness, paged-wrong-team |
| +21 min | 22:01 | Linus V. | Platform on-call replies that the application is healthy and the API belongs to Integrations. |  |
| +24 min | 22:04 | Lucy V. | Declared P1. | severity-changed-without-note |
| +26 min | 22:06 | Lucy V. | Readiness check: fail. Missing: what has been tried, and evidence. |  |
| +29 min | 22:09 | Lucy V. | Readiness check: pass. |  |
| +31 min | 22:11 | Lucy V. | Paged team 'integrations'. |  |
| +31 min | 22:11 | Paging policy | Policy pages the primary (Daphne B.). |  |
| +36 min | 22:16 | Paging policy | Policy pages the secondary (Shaggy R.). |  |
| +39 min | 22:19 | Shaggy R. | Page acknowledged. |  |
| +47 min | 22:27 | Lucy V. | Customer update sent. Initial update from the template. |  |
| +70 min | 22:50 | Facilitator | Integrations reports that a configuration rollback is deployed. Test submissions are accepted. |  |
| +88 min | 23:08 | Lucy V. | Customer update sent. Rollback deployed; asking the customer to confirm. |  |
| +92 min | 23:12 | Lucy V. | Incident resolved. Customer confirms orders are accepted. |  |
| +96 min | 23:16 | Lucy V. | Customer update sent. Resolved update sent. |  |

Scored against the targets written in the paging policy. The report measures the process, not the people.
