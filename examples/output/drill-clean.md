# Drill report: Sign-in unavailable for all customers

Weekday drill in business hours. Sign-in starts failing for every customer; the team is expected to declare P1, page Platform and keep customers informed.

- **Drill:** DRILL-2026-01
- **Started:** 2026-03-10 10:00 UTC+00:00
- **Owning team:** platform
- **Severity declared:** P1
- **Severity by the criteria:** P1
- **Result:** pass: 5 of 5 targets met, 0 deviations
- **Facilitator:** Velma D.
- **Incident lead:** Lucy V.
- **Communications:** Daphne B.

## Scorecard

| Measure | Result | Target | Status |
| --- | --- | --- | --- |
| Time to declare severity | 5 min | 10 min | met |
| Time to page the owning team | 8 min | 15 min | met |
| Time to acknowledge | 3 min | 5 min | met |
| Time to first customer update | 18 min | 30 min | met |
| Longest gap between customer updates | 27 min | 30 min | met |
| Time to status page update | 20 min | not scored | info |
| Time to resolve | 52 min | not scored | info |

## Deviations from the runbook

None.

## What to fix before the next drill

- Nothing to fix from this drill. Make the next one harder: run it outside business hours, or hold back one fact the criteria need.

## Timeline

| Offset | Time | Who | What | Deviation |
| --- | --- | --- | --- | --- |
| +0 min | 10:00 | Facilitator | Monitoring alert: every sign-in attempt in production has failed for the last two minutes. |  |
| +3 min | 10:03 | Facilitator | Helpdesk: MXML Snoopy Company, MXML Presto Company and MXML Calvin Company all report that nobody can sign in. No data is involved and no safety obligation is affected. |  |
| +5 min | 10:05 | Lucy V. | Declared P1. Sign-in unavailable for all customers in production (P1-outage-all). |  |
| +7 min | 10:07 | Lucy V. | Readiness check: pass. |  |
| +8 min | 10:08 | Lucy V. | Paged team 'platform'. |  |
| +8 min | 10:08 | Paging policy | Policy pages the primary (Linus V.). |  |
| +11 min | 10:11 | Linus V. | Page acknowledged. |  |
| +18 min | 10:18 | Daphne B. | Customer update sent. Initial update from the template. |  |
| +20 min | 10:20 | Daphne B. | Status page updated. Sign-in marked as unavailable. |  |
| +40 min | 10:40 | Facilitator | Platform reports the fix is deployed. Sign-in attempts succeed again. |  |
| +45 min | 10:45 | Daphne B. | Customer update sent. Fix deployed; sign-in is being verified. |  |
| +52 min | 10:52 | Lucy V. | Incident resolved. Sign-in verified with all three customers. |  |
| +55 min | 10:55 | Daphne B. | Customer update sent. Resolved update sent. |  |
| +56 min | 10:56 | Daphne B. | Status page updated. Sign-in marked as operational. |  |

Scored against the targets written in the paging policy. The report measures the process, not the people.
