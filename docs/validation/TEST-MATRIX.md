# Validation test matrix

[Overview](README.md) · [Test environment](test-environment/TEST-ENVIRONMENT.md) · [Findings register](findings/FINDINGS.md)

**Evidence through 28 December 2026.** This index groups related trials under one objective. A row can cover several attempts. A successful mitigation trial leaves the original failure visible.

- **PASS** means the stated objective was met in the tested setup.
- **FAIL** means the observed behavior violated the objective, even when the script successfully reproduced the defect.
- **PARTIAL** means a run completed without establishing the full objective.
- **NOT TESTED** is reserved for explicitly unexecuted scenarios. Missing records alone do not establish that a test was skipped.

## Evidence and revisions

The category and revision above each table apply to every row in that section. Chapter numbers refer to the German project handbook, version 0.1.1. **Log** refers to a reviewed lab transcript whose standalone report is pending. **Environment** links to a published summary. **Excerpt** links to selected results from the z61 rerun.

The [HA-07.1z61 report](HA-07/HA-07.1z61/README.md), [runner](HA-07/HA-07.1z61/HA-07-1z61-Gesamtabgleich.txt) and [results](HA-07/HA-07.1z61/results-excerpt.txt) cover the integrated lab exercise. They do not replace the original logs of earlier experiments.

**31 objectives through 18 December 2026** · 22 PASS · 8 FAIL · 1 PARTIAL

The tests repeated after the corrections are in the section [Regression](#regression--after-the-corrections) and are not part of this count.

## HA-01 to HA-04 · Recovery and storage

Application commit unrecorded for these infrastructure tests. The tests used a single-host Kubernetes lab.

| Test ID | Objective | Preconditions | Procedure | Expected | Observed | Status | Finding | Evidence |
|---|---|---|---|---|---|---|---|---|
| HA-01 | Replica replacement | Three instances, two quorum streams | Evict the standby ctm-pg-2 | Replace the pod and retain its storage | New pod UID, same data and WAL claims, nine marker checks passed | PASS | — | [Report](HA-01/README.md), Ch. 48 |
| HA-02 | Planned switchover | ctm-pg-1 primary | Promote ctm-pg-2 and inspect the write service | Route writes to the new primary | Service followed ctm-pg-2, former primary rejoined, all pod UIDs stable | PASS | — | [Report](HA-02/README.md), Ch. 51 |
| HA-03.2 | Logical restore | Three marker schemas | Restore the export in isolated PostgreSQL | Recover one expected marker per schema | All three queries returned their expected marker | PASS | — | Ch. 53, [HA-03 report](HA-03/README.md) |
| HA-03.3 | Automatic failover | ctm-pg-2 primary | Stop its PostgreSQL process abruptly | Promote a survivor automatically | CloudNativePG selected ctm-pg-1 | PASS | — | Ch. 54, [HA-03 report](HA-03/README.md) |
| HA-04.2–04.3 | Worker loss | ctm-pg-1 primary | Stop its worker and observe before restart | Promote while the worker remains down | ctm-pg-2 took over before worker restart | PASS | — | [Report](HA-04/README.md), Ch. 58 |

## HA-05 · Client behavior under failure

Application commit unrecorded for these infrastructure tests. The tests used a single-host Kubernetes lab.

| Test ID | Objective | Preconditions | Procedure | Expected | Observed | Status | Finding | Evidence |
|---|---|---|---|---|---|---|---|---|
| HA-05.2 | Write baseline | TLS, synchronous commit on | Write 300 transactions in one session | Complete all writes | 300 successful transactions | PASS | — | [Report](HA-05/README.md), Ch. 60 |
| HA-05.3a | Connection churn | TLS write service | Open one connection per transaction | Retain IDs 1–300 on every instance | All 300 IDs present on all three instances | PASS | — | [Report](HA-05/README.md), Ch. 61 |
| HA-05.3b | Session recovery | Active client session | End its backend after 150 inserts and reconnect | Resume on the same primary | Second session wrote IDs 151–300 | PASS | — | [Report](HA-05/README.md), Ch. 62 |
| HA-05.4 | Process loss under load | 500 scheduled writes | Stop primary process and reconcile IDs | Retain every acknowledged write | 474 acknowledged, none missing. Of 26 unknown, ID 95 persisted. ACK gap 16.11 s | PASS | — | [Report](HA-05/README.md), Ch. 64–65, 68 |
| HA-05.5 | Worker loss under load | 1,000 scheduled writes | Stop primary worker and reconcile IDs | Retain every acknowledged write | 955 acknowledged, none missing. All 45 unknown absent. ACK gap 81.15 s | PASS | — | [Report](HA-05/README.md), Ch. 67–68 |

## HA-06 · Operator and database availability

Application commit unrecorded for these infrastructure tests. Operator Helm revision 4 applies from HA-06.5y onward.

| Test ID | Objective | Preconditions | Procedure | Expected | Observed | Status | Finding | Evidence |
|---|---|---|---|---|---|---|---|---|
| HA-06.4 | Operator election | 600 writes during operator replacement | Evict the operator leader | Elect a replacement and preserve acknowledgements | New leader observed before replacement pod readiness, 600 ACKs | PASS | — | [Report](HA-06/README.md), Ch. 74 |
| HA-06.5t | Operator startup | Worker recovering | Inspect previous manager logs | Reach the Kubernetes API on startup | API connection timed out and manager startup failed | FAIL | [F-08](findings/FINDINGS.md#f-08) | [Report](HA-06/README.md), [Debugging](HA-06/DEBUGGING.md), Log |
| HA-06.6b–c | Operator recovery | Helm revision 4 with TLS init check | Restart worker hosting operator leader and standby | Recover manager and replication | TLS passed on attempt two, manager ready, two quorum streams restored | PASS | [F-08](findings/FINDINGS.md#f-08) | [Report](HA-06/README.md), [Debugging](HA-06/DEBUGGING.md), Log |
| HA-06.7d–f | Backup verification | Logical exports without role passwords | Restore in isolation with bootstrap role adjustment and compare counts | Match application table counts | 12 of 12 counts matched, 5,933 rows. No row-content comparison | PASS | — | [Report](HA-06/README.md), Log |
| HA-06.7g | Role placement | Healthy cluster with ctm-pg-2 primary | Switch to ctm-pg-3 | Place both leaders on worker 3 | Write endpoint followed ctm-pg-3, two quorum streams and three ready instances | PASS | — | [Report](HA-06/README.md), Log |
| HA-06.7h | Client baseline | TLS and synchronous commit | Submit 300 inserts | Confirm all IDs on three instances | 300 ACKs, maximum ACK gap 160 ms | PASS | — | [Report](HA-06/README.md), Log |
| HA-06.7i–j | Combined leader loss | Both leaders on worker 3 | Stop worker during 1,200 attempts and reconcile IDs and IPs | Retain confirmed writes and restore replication | 1,175 ACKs matched on all instances, 25 unknown absent, both replay gaps zero at sample | PASS | — | [Report](HA-06/README.md), [Environment](test-environment/TEST-ENVIRONMENT.md) |

## HA-07 · Billing integrity and concurrency

Application baseline `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e`. Lab guards changed between runs. The z61 runner requires this baseline even though its documentation was published later.

| Test ID | Objective | Preconditions | Procedure | Expected | Observed | Status | Finding | Evidence |
|---|---|---|---|---|---|---|---|---|
| HA-07.1q | Usage overlap | Synthetic token tariff | Finalize equal, partial and independent source cases | Charge unique usage once | Full overlap charged USD 0.20 vs 0.10. Partial charged 0.20 vs 0.15. Independent matched | FAIL | [F-01](findings/FINDINGS.md#f-01) | [History](HA-07/history/README.md), Log |
| HA-07.1s | Ambiguity guard | Lab trigger | Try six cases via SQL and CTM | Hold ambiguous inputs | Four holds and eight allowed trials. Source attribution remains unresolved | PASS | [F-01](findings/FINDINGS.md#f-01) | [History](HA-07/history/README.md), Log |
| HA-07.1i | Final line integrity | Baseline schema | Insert or move lines into a final invoice | Reject both operations | Both operations allowed | FAIL | [F-02](findings/FINDINGS.md#f-02) | [History](HA-07/history/README.md), Log |
| HA-07.1k | Concurrent total | Early line guard | Commit a line change before finalization | Reject stale header total | Final header 1.00 against lines totaling 2.00 | FAIL | [F-03](findings/FINDINGS.md#f-03) | [History](HA-07/history/README.md), Log |
| HA-07.1o1 | Integrity preview | Migration 0003 preview | Exercise header, line and closure rules | Match expected decisions | 11 header and line checks plus nine closure checks passed under rollback | PASS | [F-02](findings/FINDINGS.md#f-02), [F-03](findings/FINDINGS.md#f-03) | [History](HA-07/history/README.md), Log |
| HA-07.1z1 | Concurrent price | Early pricing guard | Commit a new price while finalizer waits | Prevent finalization on stale inputs | Stored 30.10 against reference 35.10 | FAIL | [F-04](findings/FINDINGS.md#f-04) | [History](HA-07/history/README.md), Log |
| HA-07.1z15 | Lock ordering | Real workbook importer and simulated finalizer locks | Acquire conflicting locks in opposite order | Complete without deadlock | Deadlock 40P01 reproduced, control completed | FAIL | [F-05](findings/FINDINGS.md#f-05) | [History](HA-07/history/README.md), Log |
| HA-07.1z32 | Trace stability | Final invoice | Change usage and energy separately | Preserve historical trace | Live trace changed while header and lines stayed stable | FAIL | [F-06](findings/FINDINGS.md#f-06) | [History](HA-07/history/README.md), Log |
| HA-07.1z36 | Snapshot validation | Early presence-only check | Submit invalid payloads on both paths | Reject invalid content | Ten invalid trials passed immediate checks, all rolled back | FAIL | [F-07](findings/FINDINGS.md#f-07) | [History](HA-07/history/README.md), Log |
| HA-07.1z39 | Multi-row guard | Two-hour lab fixture | Reverse, swap, remove, duplicate or add rows | Accept valid permutations and reject corrupted groups | Eight allowed and 16 rejected across SQL and CTM | PASS | [F-07](findings/FINDINGS.md#f-07) | [History](HA-07/history/README.md), Log |
| HA-07.1z58 | Retry effectiveness | One writer and one affected meter | Compare two strategies in 320 rollback trials | Measure recovery after natural timeouts | All 320 succeeded immediately in the z61 rerun. No natural retry observed | PARTIAL | [F-05](findings/FINDINGS.md#f-05) | [History](HA-07/history/README.md), [Excerpt](HA-07/HA-07.1z61/results-excerpt.txt) |
| HA-07.1z59 | Controlled timeout | Writer holds meter lock | Release after one timeout or hold through both | Recover or retain draft | Four committed retries and four intact drafts | PASS | [F-05](findings/FINDINGS.md#f-05) | [History](HA-07/history/README.md), [Excerpt](HA-07/HA-07.1z61/results-excerpt.txt) |
| HA-07.1z60 | Later request | Four drafts after exhausted retries | Finalize after release and repeat request | Commit exactly once | Four later commits, duplicate calls preserved timestamps and snapshots | PASS | [F-05](findings/FINDINGS.md#f-05), [F-07](findings/FINDINGS.md#f-07) | [History](HA-07/history/README.md), [Excerpt](HA-07/HA-07.1z61/results-excerpt.txt) |
| HA-07.1z61 | Final reconciliation | Temporary database after staged lab trials | Compare IDs, counts, totals, timestamps, JSON objects and digests | One transition and snapshot per final invoice | 31 finals, 31 transitions, 31 snapshots, zero ID differences, all 31 checks passed | PASS | [F-03](findings/FINDINGS.md#f-03), [F-07](findings/FINDINGS.md#f-07) | [History](HA-07/history/README.md), [Excerpt](HA-07/HA-07.1z61/results-excerpt.txt) |

## Regression · After the corrections

Tests of 28 December 2026 on the computer of the owner. The automated cases of each finding run in CI, see the [regression reports](../remediation/regression/README.md).

| Test ID | Objective | Preconditions | Procedure | Expected | Observed | Status | Finding | Evidence |
|---|---|---|---|---|---|---|---|---|
| F-08-R1 | Operator recovery | Commit `5f96331`, Helm revision 6 with `wait-for-api` | Restart two workers one after the other | Start the operator without a failed attempt | First API request timed out, second succeeded on both workers, three ready instances, primary unchanged | PASS | [F-08](findings/FINDINGS.md#f-08) | [Report](../remediation/regression/F-08/OPERATOR-STARTUP-REPORT.md) |
| APP-R1 | Whole application | Commit `ebf9c2b`, separate database accounts, PgBouncer, three PostgreSQL instances | Run `deploy/lab/cluster_check.py` in an API, a worker and a collector pod | Meet the rules of F-01 to F-07, F-09 and F-10 | 12 of 12 checks passed, both other accounts refused all forbidden statements | PASS | [F-02 to F-10](findings/FINDINGS.md) | [Report](../remediation/regression/CLUSTER-CHECK-REPORT.md) |
| UPG-R1 | Update with existing data | Docker Compose, version 0.1.0 with schema 2 | Update to commit `ebf9c2b` | All pages work, data is kept | Schema 14, data kept, but the dashboard answered with an error | FAIL | [F-10](findings/FINDINGS.md#f-10) | [Report](../remediation/regression/UPGRADE-CHECK-REPORT.md) |
| UPG-R2 | Repeat of UPG-R1 | Same installation | Update to commit `1d026ed` | Dashboard works | The owner reported that everything works again | PASS | [F-10](findings/FINDINGS.md#f-10) | [Report](../remediation/regression/UPGRADE-CHECK-REPORT.md) |

## Interpretation limits

An ACK is a client confirmation. An unknown outcome requires reconciliation before replay. HA-05.4 demonstrates why a missing ACK alone cannot justify resubmission. ACK gaps include client behavior and are not server-only failover times.

The reconciliation checks record consistency. They cannot establish whether independent usage sources represent the same tokens. The original experiments left F-01 open; the [correction](../remediation/regression/F-01/BILLING-BASIS-REPORT.md) followed on 28 December 2026. The lab runs also do not establish physical host resilience, production capacity or minimum hardware requirements.
