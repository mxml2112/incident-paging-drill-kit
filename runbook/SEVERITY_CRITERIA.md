# Severity criteria

<!-- Generated from examples/severity.json. Do not edit by hand. Regenerate with:
     python -m drillkit criteria-doc examples/severity.json --output runbook/SEVERITY_CRITERIA.md -->

Severity is decided from observable facts, not from how loud the request is.
Levels are checked from P1 downwards; the first level with a matching criterion
is the proposal. If nothing matches, the incident is P4.

| Level | Name | Response |
| --- | --- | --- |
| P1 | Critical | Page the owning team immediately, at any hour. First customer update within 30 minutes. |
| P2 | High | Page the owning team in business hours; notify in team chat outside them. First customer update within 60 minutes. |
| P3 | Normal | Never pages. Goes to the owning team's queue and is handled in working hours. |
| P4 | Low | Never pages. Handled in the normal queue. |

## P1 - Critical

- **P1-safety-regulatory**: Production issue that stops a customer from meeting a safety or regulatory obligation.  
  `environment = production; safety_or_regulatory = yes`
- **P1-data**: Customer data is lost or exposed to the wrong party in production.  
  `environment = production; data_risk = loss or exposure`
- **P1-outage-all**: A function is unavailable for all customers in production.  
  `environment = production; scope = all_customers; impact = unavailable`
- **P1-one-customer-blocked**: A function is unavailable for one whole customer in production and there is no workaround.  
  `environment = production; scope = one_customer; impact = unavailable; workaround = no`

## P2 - High

- **P2-degraded-all**: A function is degraded for all customers in production.  
  `environment = production; scope = all_customers; impact = degraded`
- **P2-one-customer-workaround**: A function is unavailable for one whole customer in production, and a workaround exists.  
  `environment = production; scope = one_customer; impact = unavailable; workaround = yes`
- **P2-one-customer-degraded**: A function is degraded for one whole customer in production and there is no workaround.  
  `environment = production; scope = one_customer; impact = degraded; workaround = no`

## P3 - Normal

- **P3-some-users**: A function is unavailable or degraded for some users of a customer in production.  
  `environment = production; scope = some_users; impact = unavailable or degraded`
- **P3-one-customer-degraded-workaround**: A function is degraded for one whole customer in production, and a workaround exists.  
  `environment = production; scope = one_customer; impact = degraded; workaround = yes`
- **P3-non-production-blocked**: A non-production environment is unavailable.  
  `environment = staging or sandbox; impact = unavailable`

## P4 - Low

No criteria of its own: everything that matches no higher level.

## Facts

| Fact | Question to answer | Values |
| --- | --- | --- |
| environment | Which environment is affected? | production, staging, sandbox |
| scope | Who is affected: all customers, one customer, or some users of one customer? | all_customers, one_customer, some_users |
| impact | Is the function unavailable, degraded (slow or partly failing), or is it a minor defect? | unavailable, degraded, minor |
| workaround | Is there a workaround the customer can use today? | yes, no |
| data_risk | Is customer data lost, exposed to the wrong party, or neither? | loss, exposure, none |
| safety_or_regulatory | Does it stop the customer from meeting a safety or regulatory obligation? | yes, no |

## When a fact is unknown

Do not guess. The classifier reports the candidate levels and the facts that
would settle it, for example: "cannot decide between P1 and P2 until
'workaround' is known". Until the fact is known, handle the incident as the
most severe candidate and ask the open question first.

The tool proposes a severity. A human declares it.
