# Drill guide

A drill rehearses the first 30 minutes of a major incident with nothing at
stake. The point is to find out what the process does under pressure while a
mistake still costs nothing.

## Before the drill

1. Lint the paging policy: `python -m drillkit lint-policy examples/policy.json`.
   A drill on a policy with a schedule gap tests the gap, not the team.
2. Write the scenario (see `examples/drills/`): the injects, each with the
   facts it reveals, and the owning team. Hold back at least one fact the
   severity criteria need, and decide when the facilitator reveals it.
3. Tell the owning team's on-call that a drill page is coming. Pages in a
   drill are marked as drills in their first word.
4. Agree the targets. They are the ones written in the paging policy; nobody
   invents new ones on the day.

## Roles

| Role | Does |
| --- | --- |
| Facilitator | Reads the injects at their times, answers questions only with facts from the scenario, records nothing |
| Incident lead | Runs the incident exactly as the paging runbook says |
| Communications owner | Writes the updates from the templates; in a drill they are sent to the facilitator |
| Scribe | Records every action with its time: declared severity, readiness check, page, acknowledgement, updates, resolution, wrong turns |

The scribe's record becomes the `actions` list of the scenario file. Record
wrong turns as they happened. A drill file edited to look clean teaches nothing.

## Running it

1. The facilitator reads the first inject and starts the clock.
2. Participants work the runbook. The facilitator does not hint.
3. The drill ends at resolution plus the resolved update, or at 90 minutes.
4. Score it:

   ```
   python -m drillkit drill examples/drills/drill-mistakes.json --policy examples/policy.json --criteria examples/severity.json --format html --output report.html
   ```

## Debrief without blame

Hold the debrief the same day, 30 minutes, with the report on screen.

- Start from the timeline, not from the scorecard. Walk it in order and ask
  at each step what the person knew at that moment and what the runbook, the
  record or the tool told them.
- Ask "what made that the reasonable thing to do?" instead of "why did you do
  that?". A page to the wrong team usually means the ownership table was not
  where the person looked.
- The report names deviations from the runbook, not people at fault. Each one
  is a question about the process: was the step unclear, hard to find, slower
  than the shortcut?
- Take the "what to fix before the next drill" list as the starting agenda.
  Every item gets an owner and a date, or is consciously dropped.
- The targets are the team's own. If a target was missed because it is wrong,
  change it in the policy, in writing, before the next drill.
- Nobody's drill result goes into a performance review. Say this out loud at
  the start; drills stop being honest the moment it is in doubt.

## Cadence

One drill a quarter per owning team, alternating business hours and out of
hours. After a clean drill, make the next one harder: an unknown fact, a
shift boundary, an owning team in another timezone.
