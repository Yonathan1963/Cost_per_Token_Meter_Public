# F-10 separate database accounts: evidence and plan

28 December 2026 · Base `ad37174` · **Reproduced and implemented: [step 1](DATABASE-ACCOUNTS-REPORT.md), [step 2](PROTECTED-OPERATIONS-REPORT.md)**

Migrations, API, worker, collector and seed share the database account `ctm`. It owns all tables.
PostgreSQL lets an owner switch off triggers and row-level security. The database rules from F-01 to
F-09 therefore stop mistakes and plain SQL, but not somebody who holds the password of any service.

## Reproduction

PostgreSQL 16, demo data of 3 days, one final invoice of USD 846.52. Every attempt was rolled back.
The second column is a trial account that may read and write all tables, but owns none.

| Attempt | Account `ctm` (today) | Account that is not the owner |
| --- | --- | --- |
| Change the total of a final invoice | refused | refused |
| The same, after switching off the triggers | **succeeds** | refused |
| Delete the audit log | refused | refused |
| The same, after switching off the triggers | **succeeds** (219 entries) | refused |
| Read the invoices of another tenant, after switching off row-level security | **succeeds** | refused |
| Drop a table | **succeeds** | refused |
| Change the billing basis as `system` | **succeeds** | **succeeds** |
| Confirm a usage source as `system` | **succeeds** | **succeeds** |
| Read the token hashes of all accounts | **succeeds** | **succeeds** |

A separate owner closes the first group. The last three need narrower rights per service.

## Plan

**Step 1: an owner that no service uses, and one account per service**

| Account | Used by | Rights |
| --- | --- | --- |
| `ctm` (as today) | `ctm migrate`, `ctm seed` | Owner. Its password no longer reaches a running service. |
| `ctm_api` | API | Read and write what the endpoints need. No `UPDATE` or `DELETE` on the audit log, no `TRUNCATE`. |
| `ctm_worker` | Worker | Usage, allocation, alerts and price check. No writes to invoices, sources or accounts, no token hashes. |
| `ctm_collector` | Collector | Meters, readings, leases and adapter status only. |

- `ctm migrate` sets the rights after every run from one reviewed list. A test fails if a table is
  missing in that list, or if a service needs a right that it does not have.
- The platform creates the accounts: the init script in Docker Compose, managed roles in
  CloudNativePG, the administrator for an external database. The application never creates logins.
- Existing installations keep working with one account after the upgrade. The API then logs a
  warning and `/api/v1/audit/verify` reports it, until the accounts are separated.

**Step 2: protected operations inside the API**

The API must rebuild the billing basis and authenticate tokens, so it needs those tables. In step 2
these operations move into database functions that the owner provides, and the API loses direct
access to the basis, the sources and the token hashes. This changes more code than step 1.

## Relation to ADR-003

[ADR-003](../../decisions/ADR-003-database-role-separation-and-trusted-execution.md) of 19 December
names seven roles. The plan keeps its direction with fewer accounts: `ctm_usage_writer` and
`ctm_grant_admin` belong to the producer grants of migration 0004, which the product does not use.
Migration 0013 covers that purpose.

## Limits after both steps

- The owner and a PostgreSQL superuser can still change everything. Their passwords need separate care.
- An attacker who controls the API process can still do what the API may do for any user. The hash
  chain of the audit log shows changes only while a copy of its last hash is kept elsewhere.
