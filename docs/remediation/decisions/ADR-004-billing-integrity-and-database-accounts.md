# ADR-004 - Billing integrity and database accounts

| Field | Value |
| --- | --- |
| Date | 28 December 2026 |
| Status | Accepted and implemented (migrations 0005 to 0014) |
| Findings | [F-01 to F-10](../../validation/findings/FINDINGS.md) |

## Principle

The database enforces the rules for invoices, not only the application. A rule in Python protects one path. A trigger or a
database function also covers direct SQL, concurrent sessions and later code. This works only if no service owns the tables,
so the separate accounts (decision 9) belong to it.

If the application cannot decide, it holds the usage and names the reason. It never guesses an amount.

## Decisions

| # | Decision | Alternative that was not chosen | Decided by | Report |
| --- | --- | --- | --- | --- |
| 1 | All consumers read one billing basis. Overlapping feeds are held until a policy decides | Compare totals: equal totals do not prove equal work | ADR-001 | [F-01](../regression/F-01/BILLING-BASIS-REPORT.md) |
| 2 | Only **new** usage sources wait for a confirmation. Sources with data from before the upgrade keep counting | Hold every source after the upgrade: all installations would stop billing | Owner | [F-01](../regression/F-01/BILLING-BASIS-REPORT.md) |
| 3 | Lines and total of a final invoice are protected in the database | Check in the application only | Design | [F-02, F-03](../regression/F-02-F-03/INVOICE-INTEGRITY-REPORT.md) |
| 4 | A draft stores a fingerprint of its inputs and expires if one changes, also if the amount stays the same | Compare only the amount | Design | [F-04](../regression/F-04/DRAFT-BASIS-REPORT.md) |
| 5 | All writers take locks in one order, wait at most 30 seconds, and a finalization is repeated once | Repeat without limit | Design | [F-05](../regression/F-05/LOCK-ORDER-REPORT.md) |
| 6 | The database creates the evidence of a final invoice itself. Nobody can submit it | Accept evidence with a digest: both can be changed together | Design | [F-06, F-07](../regression/F-06-F-07/EVIDENCE-REPORT.md) |
| 7 | The PostgreSQL operator waits for the Kubernetes API in an init container, and three operators run | A longer startup probe: it did not help in HA-06.5 | Design | [F-08](../regression/F-08/OPERATOR-STARTUP-REPORT.md) |
| 8 | Periods of final invoices overlap only if one invoice corrects the other | Forbid every overlap: errors could not be corrected | Owner | [F-09](../regression/F-09/CORRECTIONS-REPORT.md) |
| 9 | API, worker and collector have their own accounts without ownership | Seven roles (ADR-003): more secrets and setup without a use today | Design | [F-10, step 1](../regression/F-10/DATABASE-ACCOUNTS-REPORT.md) |
| 10 | Database functions write the billing basis and check the token of an operator for decisions | Stop after step 1: the API could still write the basis | Owner | [F-10, step 2](../regression/F-10/PROTECTED-OPERATIONS-REPORT.md) |

## Consequences

- Migrations only add. A new table needs an entry in `src/ctm/accounts.py`, and a test fails without it.
- A service without a needed right fails at that statement. Two such gaps were found in real installations and corrected,
  see the [cluster report](../regression/CLUSTER-CHECK-REPORT.md) and the [update report](../regression/UPGRADE-CHECK-REPORT.md).
- Helm installations switch to separate accounts with a second upgrade. Until then, all services use the owner and log a warning.
- Invoices that were final before migration 0011 have no evidence and never get one.
- Remaining limits are listed in each report. F-02 to F-10 stay VERIFIED and open for improvement by decision of the owner.
