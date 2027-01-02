# Update of a Docker Compose installation from 0.1.0

[Findings](../../validation/findings/FINDINGS.md) · [Cluster check](CLUSTER-CHECK-REPORT.md) · [How to update](../../en/operations.md#46-update-a-docker-compose-installation)

On 28 December 2026 the owner updated the Docker Compose installation from version 0.1.0 with schema 2 to the current
state with schema 14. The data stayed. The first update showed an error in the dashboard, which is corrected.

## Rehearsal in a test environment

Version 0.1.0 (commit `1711ae6`) ran against PostgreSQL 16 with 13 days of demo data, two invoices and a published rate
card. Then the current version took over the same database. Docker itself was not part of this rehearsal.

| Check | Result |
| --- | --- |
| Data before | 18,775 usage rows, 165,412 meter readings |
| Migrations 0003 to 0014 | 1.2 s |
| Usage per tenant | kept, and it went on counting |
| Held usage | none; the existing source was confirmed by the migration |
| Final invoice | unchanged, evidence `unavailable` as intended |
| Old draft | cannot become final; a new draft works |
| Audit chain | valid |
| Database account of the API | no complaint |

## Update by the owner

| Step | Result |
| --- | --- |
| Backup with `pg_dump` | 32.5 MB |
| `docker compose up -d --build` with commit `ebf9c2b` | all services started; `accounts`, `migrate` and `seed` ended |
| `/healthz/ready` | `ok`, schema 14, version 0.1.1 |
| *Meters & adapters* | 5 of 5 adapters deliver |
| Dashboard | **Internal Server Error** |
| Update to commit `1d026ed` | the owner reported that everything works again |

## Found by this update

The dashboard stores an alert if meters have too few readings. The account `ctm_api` had no right to insert into `alert`
(*permission denied for table alert*). It appeared only here, because all earlier tests had complete readings. The API now has the
right, a test repeats the situation, and all other write statements in the code were compared with the rights of their service.

## Limits

- The way back to 0.1.0 and the restore of the backup were not tested.
- The number of rows was not compared before and after the update by the owner.
- Large databases were not tested. Migrations and the first calculation then take longer.
