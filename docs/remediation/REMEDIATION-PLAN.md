# Cost per Token Meter — Phase 2 remediation plan

18 December 2026 · FIX-01.1 · Planning baseline

> **State on 28 December 2026:** this plan is carried out. The text below shows the planning of 18 December and stays unchanged.
> F-01 is closed, F-02 to F-08 are verified, and F-09 and F-10 were added later. See the [findings register](../validation/findings/FINDINGS.md),
> the [decisions](decisions/README.md) and the [regression reports](regression/README.md).

## Reference point

| Reference | Value |
| --- | --- |
| Application | 0.1.1 on main |
| Baseline tag | `baseline/ha-validation-2026-12-18` |
| Baseline commit | `62fef565b084784ac9b54e4a68c275a7e68f9350` |
| Original lab commit | `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e` |

The [findings register](../validation/findings/FINDINGS.md) governs severity and historical evidence. The [test matrix](../validation/TEST-MATRIX.md) records 31 objectives across seven series, with 22 PASS, 8 FAIL and 1 PARTIAL. These counts describe the historical experiments only. Preserve the validation archive and its manifests.

Static review covered the two shipped migrations, billing, rollup, allocation, transaction handling, migration runner, worker, selected API, CLI and workbook paths, and the test suite. The inventory identified nine unit tests and eight integration tests. No tests ran during this review. F-08 relies on the HA-06 reports pending deployment review.

## Why this order

Resolve usage identity first. A correct sum and a valid snapshot can still preserve a double charge. Define the lock order before introducing new finalization locks. Protect lines before relying on their sum. Validate the billing basis before freezing it, then serve the frozen evidence. F-08 is independent of the billing sequence.

P0 identifies foundational work, P1 covers dependent billing controls and P2 tracks the separate infrastructure investigation. These priorities leave the registered severities unchanged.

## FIX-01.2 — Isolated regression environment

- Use a dedicated test database and a non-superuser role. Before any DDL, check the actual server, database and role against the approved target. Stop on missing or ambiguous identity. Never fall back to the application database.
- [conftest.py](../../tests/conftest.py) skips database tests without `CTM_TEST_DATABASE_URL`. Its session schema shares the selected database and teardown runs `DROP SCHEMA ... CASCADE`. Agree on cleanup before execution. Use independent fixtures for mutating cases and separate connections for concurrency.
- Establish baseline results, including skips. Reproduce each applicable failure before changing code. For lab-only mechanisms, specify acceptance tests against the proposed implementation and identify the experiment separately.
- Keep migrations 0001 and 0002 intact. Review the archived 0003 preview only as experimental evidence. Test new forward migrations through [the runner](../../src/ctm/migrate.py) on fresh and populated databases. Check existing data, prior-version compatibility, failed migration rollback and repeated execution.

## Work packages and acceptance criteria

### FIX-02 — F-01 · High · P0 · Usage identity

The interval key includes source. Request IDs deduplicate individual requests within one path. [Rollup](../../src/ctm/engine/rollup.py) replaces its own rows and [billing](../../src/ctm/engine/billing.py) sums across sources. The EOT and energy views also consume those intervals.

Decide which source owns each workload or define a shared event identity before aggregation. Hold ambiguous usage for resolution. Preserve independent usage in overlapping time windows. Apply the same decision to billing, allocation and trace evidence.

Repeat HA-07.1q and HA-07.1s with known unique events. At USD 1,000 per million tokens, expect USD 0.10 for full overlap, 0.15 for partial overlap and 0.20 for independent usage. Verify replay, partial-hour boundaries, EOT and energy shares.

### FIX-03 — F-05 · Medium · P0 · Concurrent writers

Map lock acquisition across import, audit, rollup, allocation, direct SQL and finalization. Include the existing transaction advisory lock 424242. Define one acquisition order and bounded waits. Recheck each later writer against it. HA-07.1z15 used a simulated finalizer lock sequence.

Exercise real concurrent writers and finalizers. Distinguish PostgreSQL deadlock 40P01 from lab timeout Z7310. Evaluate one retry in a fresh transaction after a confirmed rollback. Reconcile unknown commit outcomes before replay. Verify release, exhaustion with an intact draft, later success, duplicate requests and throughput. HA-07.1z58 remains PARTIAL. Use controlled conflicts as in z59 and z60.

### FIX-04 — F-02 · High · P1 · Final invoice lines

The [current guard](../../db/migrations/0002_application.sql) checks the old parent on update and delete. Protect inserts and both parents of a move under the agreed locking rules. Repeat HA-07.1i and the line controls from HA-07.1o1 through direct SQL and application roles. Reject edits involving final invoices while preserving valid draft edits. Race each write direction against finalization.

### FIX-05 — F-03 · High · P1 · Invoice totals

Enforce the finalization transition and equality between header total and stored line sum in the database. Test both commit orders from HA-07.1k and the closure controls from HA-07.1o1. Reject missing amounts, NaN, empty drafts, direct final inserts, missing timestamps and mismatches. Accept a valid zero line. Check cent rounding against the workbook and exact stored amounts.

### FIX-06 — F-04 · High · P1 · Current billing basis

The [worker](../../src/ctm/worker.py) commits rollup and allocation separately. Ensure the draft and finalization use a coherent input set. Compare inputs even when the rounded total stays unchanged. Protect the validation window across SQL and application writes. Define treatment of late corrections before release.

Repeat HA-07.1z1 with both writer orders. Cover both tariffs, usage, deployment, token class, rates, capacity, weights and energy. Compare with a fresh draft. Reject stale or mixed inputs and preserve the draft on failure.

### FIX-07 — F-07 · High · P1 · Snapshot integrity

Define a versioned snapshot and restricted write path. Validate content against authoritative billing inputs. A matching digest alone cannot prove accuracy. Commit one snapshot and one transition atomically with each new final invoice.

Repeat HA-07.1z36, z39, z60 and z61. Accept valid permutations. Reject malformed, missing, duplicated, extra, reassigned or jointly altered payload and digest data. Verify rollback, tenant isolation, unchanged timestamps on replay and one-to-one ID reconciliation.

### FIX-08 — F-06 · High · P1 · Historical trace

Serve validated frozen evidence for final invoices. Label live data separately. Define an explicit unavailable state for legacy invoices without evidence. Repeat HA-07.1z32 and z33 through the API. Change usage and energy independently after finalization. Verify stable historical values and digest, authorized access and the legacy response.

### FIX-09 — F-08 · Medium · P2 · Operator recovery

Review [HA-06 debugging](../validation/HA-06/DEBUGGING.md) and the operator release configuration. The observed API timeout does not identify a networking root cause. Evaluate the revision 4 TLS init check only in an approved isolated HA lab. Repeat HA-06.5t and HA-06.6b–c across workers and longer API interruptions. Record attempts, manager readiness, replication recovery and acknowledged write reconciliation.

## FIX-10 — Integrated regression and closure

Run the existing suite and new cases together. Reconcile invoices, lines, totals, transitions, timestamps, snapshots and digests by ID. Independently compare billed quantities with known unique events. Retain the independent-source control. Report skipped, partial and failed tests explicitly.

Keep each fix separately tested and versioned. Store new evidence under `docs/remediation/regression/<finding-id>/<run-id>/`. Record the historical test ID, environment, change commit, test revision, expected and observed results, limitations and disposition. Exclude credentials and generated secrets.

Follow the register's IMPLEMENTED, VERIFIED and CLOSED criteria. Link new evidence without rewriting historical outcomes. Obtain explicit agreement before deletion, deployment, commit or push. Keep the running Compose system and Kubernetes cluster unchanged.
