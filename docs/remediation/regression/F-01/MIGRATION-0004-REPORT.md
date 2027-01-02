# F-01 migration 0004 regression report

FIX-02.3D.15 | 19 December 2026 | Local validation passed | **F-01 remains open**

## Tested revision

- Base on main: `1bddb3c71b705d45fb2cce3cbb88dd0fd9d6e7b3`
- Pending file: `db/migrations/0004_usage_producer_authorization.sql`
- SHA256: `fdd90c7a1f892285125008c86b9f299836038e19a4f5aeee83f249661fded25c`
- Isolated PostgreSQL 16.16 database `ctm_regression`, role `ctm_regression_runner`.
- References: [ADR-002](../../decisions/ADR-002-usage-producer-authorization.md)
  and [migration design](../../MIGRATION-0004-DESIGN.md).

## Database checks

The following results summarize the local runner output. Each database
exercise used a fresh schema, rolled back and passed an independent postcheck.

| Step | Result | Evidence |
| --- | --- | --- |
| D.12 | PASS | Three tables with forced RLS and zero policies, six foreign keys, exclusion constraint, generated range, sequence, indexes and six trigger bindings including two audit hooks. Repeat migration preserved the ledger and table identities. |
| D.13A-R1 | PASS | All six application contexts saw active RLS and empty reads on all three tables. Each binding insert failed with 42501. |
| D.13B | 12/12 | Binding uniqueness, parent references, producer pairing and observation attribution including revision checks. |
| D.13C | 18/18 | Grant revisions, exclusion and adjacency, attribution, cancellation, revocation, reissue and audit checks. |
| D.13D | 10/10 | A late DDL collision (42P07) rolled back cleanly. Upgrade and repeat execution preserved all 44 existing tables, their identities, data and invoice states. No automatic bindings, grants or attributions appeared. |
| D.13E | 9/9 | UPDATE, DELETE and TRUNCATE attempts on each table raised 23514 from the expected trigger function. Audit and migration state were restored. |

The initial D.13A run stopped because the diagnostic table field was absent.
R1 confirmed SQLSTATE 42501, routine ExecWithCheckOptions and the target
in the message for system, operator, finance, auditor, ingest and tenant_viewer.
The initial incomplete run is excluded from passing results.

D.13B, D.13C and D.13E used temporary fixture policies to exercise constraints
and triggers. Those policies were rolled back. The tested grant UPDATE was an
unauthorized rewrite. D.13C separately verified permitted revocation.
TRUNCATE included dependent tables where required and used RESTRICT.

## D.14 regression with migrations 0001 through 0004

| Suite | Passed |
| --- | ---: |
| Baseline unit | 9/9 |
| Integration | 8/8 |
| Usage engine | 124/124 |
| Total | 141/141 |

Pytest exited with code 0. All four migration checksums matched the registry.
After fixture cleanup, public was the only user schema and contained zero
tables. The working tree still contained only the pending migration as an
untracked change. The database exercises above are separate from the 141 tests.

## Remaining scope

The three tables default to deny. These results establish schema behavior
under the tested conditions. Application authorization, concurrent grant
changes during ingestion and end-to-end billing still require verification.
The [F-01 matrix](F-01-TEST-MATRIX.md) and historical reproduction results
remain unchanged. This report authorizes no deployment.
