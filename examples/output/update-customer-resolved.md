Subject: [INC-0001] Resolved: Nightly export job fails for MXML Snoopy Company

Hello MXML Snoopy Company team,

The incident is resolved.

- What happened: The nightly export job for MXML Snoopy Company failed at the upload step with "destination rejected the file".
- Started: 2026-03-10 02:10 UTC+00:00
- Resolved: 2026-03-10 03:45 UTC+00:00
- What fixed it: The export job was pointed at the current storage credentials and the delayed export was delivered at 03:45.
- Cause: The storage credentials were rotated on 9 March and the export job kept a copy of the old ones.
- What we are changing so it does not happen again: The export job now reads credentials at run time, and credential rotation has a checklist step that runs every scheduled job once.

If you still see the problem, reply to this message and it reopens with the
same people.

Lucy V.
Northfield Support
