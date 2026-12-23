# Readiness check: INC-0002

- **Declared severity:** P1
- **Owning team:** backend
- **Result:** NOT READY (10 errors, 1 warning)

## Findings

- **ERROR** `missing-field` (scope): 'scope' is required before a P1 page and is empty.
  - Fix: Who is affected: all customers, one customer, or which users.
- **ERROR** `missing-field` (customer_contact): 'customer_contact' is required before a P1 page and is empty.
  - Fix: Who the responder can reach at the customer (kept in the helpdesk, not sent to the pager).
- **ERROR** `missing-field` (tried): 'tried' is required before a P1 page and is empty.
  - Fix: What has been tried so far. 'Nothing yet' is a valid answer; an empty field is not.
- **ERROR** `missing-evidence` (steps_to_reproduce): Neither 'steps_to_reproduce' nor 'evidence' is filled in.
  - Fix: Give the responder something to look at: the steps, an error text, a request id or a time window.
- **WARNING** `vague-language` (summary): 'summary' carries urgency words instead of facts: ASAP, urgent, repeated exclamation marks.
  - Fix: The severity already states the urgency. Replace the words with what is observed.
- **ERROR** `personal-data` (impact): 'impact' is sent to the pager and contains an e-mail address.
  - Fix: Move contact details to 'customer_contact'; refer to people by role in pager fields.
- **ERROR** `personal-data` (impact): 'impact' is sent to the pager and contains a phone number.
  - Fix: Move contact details to 'customer_contact'; refer to people by role in pager fields.
- **ERROR** `no-observable-symptom` (summary): The summary says 'not working' without an observable symptom.
  - Fix: Say what a responder would see: the error text, the status code, the step that fails.
- **ERROR** `timestamp-without-timezone` (started_at): 'started_at' is '2026-03-11 14:05' with no timezone.
  - Fix: Write it with a UTC offset, for example 2026-03-10T02:10:00+00:00.
- **ERROR** `timestamp-invalid` (detected_at): 'detected_at' is '11/03/2026 2pm', which is not an ISO 8601 timestamp.
  - Fix: Write it as YYYY-MM-DDTHH:MM:SS+HH:MM.
- **ERROR** `unknown-team` (owning_team): Owning team 'backend' does not exist in the paging policy.
  - Fix: Use one of: integrations, platform.

Fix the errors and run the check again before anyone is paged.
