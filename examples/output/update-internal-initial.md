[P1] INC-0001 declared: Nightly export job fails for MXML Snoopy Company

- Customer: MXML Snoopy Company
- Summary: The nightly export job for MXML Snoopy Company fails at the upload step with "destination rejected the file".
- Impact: The daily export cannot be delivered to the customer's finance system, and there is no manual export.
- Scope: All users of one customer. No other customer runs this export.
- Started: 2026-03-10 02:10 UTC+00:00
- Owning team: platform
- Incident lead: Lucy V.
- Tried so far: Re-ran the job twice with the same result. Confirmed the customer changed nothing on their side.
- Doing now: The Platform on-call engineer has been paged and is examining the upload step of the export job.

Next internal update by 2026-03-10 03:10 UTC+00:00. Questions go to the incident
lead in the incident thread, not to the on-call engineer.
