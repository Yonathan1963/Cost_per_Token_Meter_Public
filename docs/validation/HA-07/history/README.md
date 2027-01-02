# HA-07 — Invoice integrity experiments

[Overview](../../README.md) · [Test matrix](../../TEST-MATRIX.md) · [Findings](../../findings/FINDINGS.md) · [Environment](../../test-environment/TEST-ENVIRONMENT.md) · [Final reconciliation](../HA-07.1z61/README.md)

**Six objectives passed, seven failed and one was partially demonstrated.** The 31 invoices in the final reconciliation are a separate count. They describe the resulting laboratory data, not the number of objectives passed.

[Script index](SCRIPTS.md) · [Troubleshooting](DEBUGGING.md) · [Objective summary](results-summary.txt) · [Checksums](SHA256SUMS)

## Scope

Historical experiments on 17–18 December 2026 used source revision e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e. The series progressed from static inspection and synthetic calculations through isolated PostgreSQL 16.16 trials. The runner used labuser without superuser or BYPASSRLS privileges. Some experiments used SQLite in memory. Assertions in archived scripts describe expected outcomes. The matrix and published results document observed outcomes.

> Archive only. Do not execute this collection as a batch. Some scripts create containers, modify temporary schemas or intentionally provoke transaction failures. The [migration preview](0003_invoice_integrity.sql.txt) is stored as text outside the migration directory. Later experiments add further guards in the lab. This archive installs none of them.

## 1. Identify billable usage

[HA-07.1q](HA-07-1q-Anwendungstest.txt) showed that a consistent invoice can still charge twice for the same usage. At USD 1,000 per million tokens, full overlap produced USD 0.20 instead of 0.10. Partial overlap produced 0.20 instead of 0.15. Independent sources correctly totaled 0.20. The ambiguity guard held four of twelve SQL and CTM trials. Resolving source identity remains open under [F-01](../../findings/FINDINGS.md#f-01).

## 2. Protect the transition to final

The original rules allowed inserting a line into a final invoice and moving a draft line into one. Protecting both source and destination closed those cases in the fixture. A concurrent line change still produced a final header of 1.00 with lines totaling 2.00. Checking totals during finalization held the inconsistent draft. Correction to 2.00 allowed finalization. The preview passed 11 header and line checks and nine closure checks under rollback. The migration runner moved from version 2 to 3 and stayed at 3 on repetition.

## 3. Recheck the billing basis

The experiments varied token class, deployment, tariff, capacity and energy components. Identical rounded amounts could hide a changed price. In z1 a concurrent price change left 30.10 stored against a 35.10 reference. Rechecking after the audit lock addressed the price case. Usage and energy writers could still commit independently. Table locks blocked unrelated periods. Later trials narrowed protection by day and tenant for usage, with separate energy coverage.

## 4. Measure contention

The real importer and simulated finalizer reproduced a deadlock in z15. Reversing the lock order moved the risk to another writer path in z17. Prelocking reduced the median writer throughput by 10.6% against the matched control in z21.

| z25 strategy | Median writer TPS | Successful scheduled trials | Exhausted |
|---|---:|---:|---:|
| Writer only | 308.33 | N/A | N/A |
| Days first | 305.67 | 76/144 | 68 |
| Audit wait | 292.67 | 144/144 | 0 |

These trials rolled back finalizations. At 128 scheduled requests per second in z26, writer throughput fell to 138.5 TPS and ten scheduled starts were missed. These are local workload observations. The competing finalizers in z28 produced one commit and one rejection with a stable timestamp.

## 5. Preserve evidence

Live trace values changed after source edits even though invoice lines and headers remained stable. A stored snapshot retained the original usage and energy. Presence checks alone admitted ten invalid payloads in rolled-back trials. Content checks covered digest, JSON, row values and multiplicity. In z39 both SQL and CTM accepted reordered rows and rejected swaps, omissions, duplicates and extras. Later experiments extended coverage to invoice headers and meter readings.

## 6. Distinguish a successful run from a tested retry

All 320 scheduled requests succeeded immediately in the z61 repeat of z58. Natural retry effectiveness remains PARTIAL. Controlled contention in z59 produced four successful retries and four intact drafts after exhaustion. Four later requests in z60 finalized those drafts. Duplicate attempts preserved timestamps and snapshots.

The [published excerpt](../HA-07.1z61/results-excerpt.txt) records 31 final invoices, 31 transitions and 31 snapshots. Both ID comparisons had zero differences. All 31 totals, timestamps, JSON and digest checks passed. This result applies to the staged lab configuration. It does not resolve source attribution or establish production readiness.
