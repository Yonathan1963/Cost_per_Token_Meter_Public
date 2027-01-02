# F-10 step 1: one database account per service

28 December 2026 · Branch `feat/f10-service-accounts` · **Implemented, tested in the lab; continued in [step 2](PROTECTED-OPERATIONS-REPORT.md)**

API, worker and collector no longer use the account that owns the tables. The
[evidence and plan](DATABASE-ACCOUNTS-PLAN.md) describes the finding and both steps.

## What changed

| Part | Change |
| --- | --- |
| `src/ctm/accounts.py` | One list of rights per service. `ctm migrate` applies it on every run and removes other rights. No new migration. |
| Docker Compose | The new service `accounts` creates the accounts on every start, also for an existing database. Only `migrate` and `seed` get the owner. |
| Helm | CloudNativePG creates the accounts, their passwords are generated and kept. `database.separateAccounts` switches the services over. |
| Services | Log a warning at the start if their account owns the tables or is a superuser. `GET /api/v1/audit/verify` reports it as `database_account`. |

## Result

The attempts of the plan, now with the real accounts:

| Attempt | API | Worker | Collector |
| --- | --- | --- | --- |
| Switch off triggers or row-level security, drop a table, replace a function | refused | refused | refused |
| Edit or delete audit entries and frozen evidence | refused | refused | refused |
| Change an invoice, confirm a source, change a price list | by its rules | refused | refused |
| Read token hashes | **possible** | refused | refused |
| Change the billing basis | **possible** | **possible** | refused |
| Read audit entries | possible | refused | refused |

## Checked

- The whole test suite runs API, worker and collector with their own accounts, in CI too. This found
  one missing right: the collector writes an audit entry when a GPU gets another deployment.
- `tests/test_service_accounts.py`: the refused attempts, all worker jobs including late usage and
  changed prices, and a check that every table has an entry in the list.
- Docker Compose: a running installation from the previous version was updated in place. All services
  then used their own account, readings and allocation went on, and no right was missing.
- Helm: installed the previous chart, then upgraded twice with `--reuse-values` against the
  Kubernetes API 1.31 with the CloudNativePG definitions. The generated passwords stayed the same.
- First installation in a real cluster (Docker Desktop, 28 December 2026): the API never became ready.
  CloudNativePG lets only the owner connect to the database, so PostgreSQL refused all three accounts
  with *permission denied for database*. `ctm migrate` now also grants `CONNECT`, with a test for it.
  The [repeated test](../CLUSTER-CHECK-REPORT.md) passed for all three accounts, the API through the PgBouncer pooler.
- Update of a Docker Compose installation with older data (28 December 2026): the dashboard answered with
  *Internal Server Error*. The dashboard and the quality page store an alert when they find missing or
  implausible readings, and the API had no right to insert alerts. Days without a finding hid this from
  every earlier check. The API now has the right, with a test for it.

## Limits

1. The API still needs the billing basis, the sources and the token hashes. The worker must rebuild
   the basis. Resolved with [step 2](PROTECTED-OPERATIONS-REPORT.md).
2. A service can still set its own context to `system`, so row-level security separates tenants
   only as long as the API works correctly.
3. A service can append audit entries with any actor name, but not change existing ones.
4. The services knew the password of `ctm` before. Change it after the switch.
5. `ctm seed` in Docker Compose runs with the owner on every start, and ends afterwards.
