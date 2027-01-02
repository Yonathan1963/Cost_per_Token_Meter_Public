# Validation findings

[Validation overview](../README.md) · [Test environment](../test-environment/TEST-ENVIRONMENT.md) · [HA-07.1z61 report](../HA-07/HA-07.1z61/README.md)

**Evidence reviewed through 28 December 2026.** This first register covers invoice integrity and the HA-06 operator restart investigation. F-01 is closed. F-02 through F-10 are verified in the Docker Desktop cluster of the owner. F-01 retains its original identifier. F-02 through F-10 are assigned here. Test IDs identify experiments, not separate defects.

All corrections are part of the application. VERIFIED findings stay open for further improvement, as the owner decided on 28 December 2026. Each report lists its remaining limits. The [regression index](../../remediation/regression/README.md) leads to all reports, and the [decision index](../../remediation/decisions/README.md) to the design decisions.

## Register

| ID | Finding | Severity | Latest evidence | Scope |
| --- | --- | --- | --- | --- |
| [F-01](#f-01) | Overlapping usage can inflate charges | High | CLOSED | Application |
| [F-02](#f-02) | Lines can be added to a final invoice | High | VERIFIED | Application schema |
| [F-03](#f-03) | Finalization can accept inconsistent totals | High | VERIFIED | Schema and preview guards |
| [F-04](#f-04) | A draft can outlive its pricing or usage basis | High | VERIFIED | Billing and lab guards |
| [F-05](#f-05) | Conflicting lock order can abort finalization | Medium | VERIFIED | Experimental locking design |
| [F-06](#f-06) | Historical trace changes with live data | High | VERIFIED | Application trace and lab snapshot |
| [F-07](#f-07) | Snapshot checks can accept invalid evidence | High | VERIFIED | Experimental snapshot design |
| [F-08](#f-08) | Operator startup can fail during worker recovery | Medium | VERIFIED | Docker Desktop HA lab |
| [F-09](#f-09) | Invoices with overlapping periods charge the same usage twice | High | VERIFIED | Billing |
| [F-10](#f-10) | All services share the owner account of the database | High | VERIFIED | Database accounts |

Severity is a provisional assessment of potential impact. High covers incorrect charges, changes to final records or unreliable billing evidence. Medium covers observed disruption or retries where the experiment did not establish loss of confirmed data. The tests used synthetic data and do not establish customer impact.

## How to read the status

| Status | Evidence required |
| --- | --- |
| OPEN | An observation needs investigation. |
| REPRODUCED | A controlled test demonstrates the failure. |
| MITIGATION TESTED | A candidate control passed named scenarios. Integration or broader verification remains open. |
| IMPLEMENTED | A linked product or deployment change contains the correction. |
| VERIFIED | A regression test passes against that change in the intended environment. |
| CLOSED | The verification evidence and disposition of remaining risks are recorded. |

When advancing a finding, retain its ID and add the change commit, test revision, result and remaining limitations. The application baseline for HA-07 was `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e`. The [lab runner](../HA-07/HA-07.1z61/HA-07-1z61-Gesamtabgleich.txt) adds migration preview 0003 and experimental checks in stages. The [results excerpt](../HA-07/HA-07.1z61/results-excerpt.txt) covers selected later checks. Earlier experiment IDs below refer to lab runs whose individual reports are still pending.

## F-01

**Overlapping usage can inflate charges** · Gateway ingestion, request rollup and billing · HA-07.1d–g, q–s

Feed the same 100 tokens through gateway and request rollup, then generate and finalize the invoice. At the synthetic rate of USD 1,000 per million tokens, the final charge was USD 0.20 instead of USD 0.10. Partial overlap produced USD 0.20 instead of USD 0.15. Two independent sources correctly produced USD 0.20.

The lab guard held ambiguous cases with `Z7201`. A hold cannot determine the correct billable quantity. Define source ownership or shared event identity, then verify full overlap, partial overlap, independent usage and repeated ingestion against known unique events. Preserve the independent-usage control.

Update of 28 December 2026: a shared billing basis is connected to all consumers. Full overlap is charged USD 0.10 and partial overlap USD 0.15 with event identity, and both are held without a policy. The [integration report](../../remediation/regression/F-01/BILLING-BASIS-REPORT.md) lists the acceptance cases and the known limits. In the re-review, migration 0012 added a check of published rate cards, and migration 0013 the confirmation of new sources (S06) and the accounts per source.

**Closed on 28 December 2026.** The owner first accepted it provisionally. The review after the other findings is done: S06 is resolved with migration 0013, and the shared database account (limit 2) became [F-10](#f-10). The owner decided to close F-01 once the F-08 test in the cluster has passed, which happened the same day. The remaining limits are in the integration report.

## F-02

**Lines can be added to a final invoice** · Invoice line triggers · HA-07.1i–j, o1

In the baseline schema, insert a line into a final invoice or move a draft line to a final invoice. Both operations succeeded even though updates and deletes of existing final lines were blocked.

The preview checked source and destination parents. Seven prohibited operations were blocked and four draft controls remained available. Verify the migration with application roles, direct SQL and concurrent edits before closure.

Update of 28 December 2026: migration 0007 blocks every line change that involves a final invoice, also for direct SQL and concurrent sessions. See the [report](../../remediation/regression/F-02-F-03/INVOICE-INTEGRITY-REPORT.md) for cases and limits.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-03

**Finalization can accept inconsistent totals** · Invoice header and line consistency · HA-07.1k–m, o1, p

Insert a second line while another session attempts finalization. With the line writer first, the early candidate stored a header of 1.00 against lines totaling 2.00. Row locks alone did not enforce the sum.

The revised candidate held the mismatch and allowed a corrected total of 2.00. It also checked missing amounts, empty drafts, direct final inserts, missing timestamps and NaN. A zero-value line remained valid. Verify these rules through the shipped migration runner and both write paths.

Update of 28 December 2026: migration 0007 enforces these rules in the database. The same [report](../../remediation/regression/F-02-F-03/INVOICE-INTEGRITY-REPORT.md) lists the cases and limits. Invoices that were final before the migration are not checked, the report contains a query for them.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-04

**A draft can outlive its pricing or usage basis** · Billing inputs and finalization · HA-07.1t–y, z1–z5, z29–z31

Generate a draft, then change usage, deployment, token class, price, capacity or energy inputs before finalizing. Compare with a freshly generated draft. In one concurrent price trial the stored final was 30.10 against a reference of 35.10. Other changes left the rounded amount unchanged while changing its basis.

Lab checks compared the billing inputs and protected the finalization window. Direct SQL initially bypassed day locks. Later tests blocked conflicting writes in the tested window. Verify all tariff types, source writers and direct SQL against a single integrated implementation. Define how late corrections are handled after finalization.

Update of 28 December 2026: a draft stores a fingerprint of all its inputs, and the database refuses to finalize it if they changed (migration 0008). This covers both tariffs, all inputs above, direct SQL and concurrent changes. See the [report](../../remediation/regression/F-04/DRAFT-BASIS-REPORT.md) for the behavior after finalization and the limits.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-05

**Conflicting lock order can abort finalization** · Import, audit and billing concurrency · HA-07.1z11, z15–z18, z21–z25, z55–z60

Have one session hold the audit lock and request a day lock while the other takes the reverse order. PostgreSQL reported `40P01`. The workbook trial used the real importer and a simulated finalizer lock sequence. Reversing only the finalizer order moved the conflict to another writer sequence.

Tested controls included consistent acquisition order, bounded waits and a single retry in a fresh transaction. Meter timeouts (`Z7310`) are distinct from deadlocks. Four controlled retries succeeded after release. Four persistent conflicts preserved drafts. Verify mixed writers and real finalizers together, including throughput and exhaustion behavior. No general deadlock-free guarantee has been established.

Update of 28 December 2026: all writers take their locks in one order (migration 0010), waiting is limited to 30 seconds, and an aborted finalization is repeated once. Real writers and finalizers were tested together. See the [report](../../remediation/regression/F-05/LOCK-ORDER-REPORT.md) for the order and the limits.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-06

**Historical trace changes with live data** · Billing trace · HA-07.1z32–z33, z42a

Finalize an invoice, then change the source token count or facility energy from 100 to 150. The live trace changed while the header and lines remained stable.

The lab snapshot retained the original value and digest. Verify that the application serves the frozen evidence for final invoices, labels live data separately and explicitly handles older invoices that lack snapshots.

Update of 28 December 2026: the trace of a final invoice shows frozen evidence, live data is labeled, and older invoices answer `unavailable` (migration 0011). See the [report](../../remediation/regression/F-06-F-07/EVIDENCE-REPORT.md).

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-07

**Snapshot checks can accept invalid evidence** · Lab snapshot storage and validation · HA-07.1z34a–z41, z46, z61

In the early prototype, change payload and digest together or submit malformed or incomplete content. An existence check accepted ten invalid trials across SQL and CTM. Matching a locally recomputed digest did not establish source accuracy.

The guarded trials rejected the ten cases. Additional tests checked missing, duplicated, extra and reassigned rows, and rollback behavior. The final reconciliation matched 31 invoices, transitions and snapshots by ID. It did not independently reconstruct every historical input. Verify the integrated snapshot format, write permissions and read path before closure.

Update of 28 December 2026: nobody can submit evidence anymore. The database creates it from the billing inputs when an invoice becomes final, and its digest is also in the audit chain. See the [report](../../remediation/regression/F-06-F-07/EVIDENCE-REPORT.md) for the checks and limits.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-08

**Operator startup can fail during worker recovery** · CloudNativePG operator · HA-06.5r–z, HA-06.6a–c

During recovery, a manager timed out reaching the Kubernetes API at startup. The manager restarted. The logs do not establish which networking component caused the timeout.

Lab Helm revision 4 added a TLS readiness check in an init container. In the worker restart test the first TLS attempt timed out, the second succeeded and the manager became ready. Both replication streams recovered. Document the deployment change and repeat recovery across workers and longer API interruptions before recommending wider use.

Update of 28 December 2026: `deploy/cnpg-operator` contains the deployment change, and the operations guide describes it. The failure and the recovery after 45 seconds were reproduced with the real operator and API server, but without nodes. The owner then restarted two workers one after the other in the Docker Desktop cluster. Both times the first request to the API timed out, the second succeeded and the operator started without a failed attempt. All three database instances were ready afterwards. A failure of the API alone is not covered. See the [report](../../remediation/regression/F-08/OPERATOR-STARTUP-REPORT.md).

## F-09

**Invoices with overlapping periods charge the same usage twice** · Draft generation and finalization · found on 28 December 2026

Finalize the invoice of a tenant for 5 October. Then generate and finalize an invoice for 4 and 5 October. Both succeeded, and the usage of 5 October was charged USD 0.10 in each. The application only refuses a second invoice for exactly the same period.

The owner decided on 28 December 2026 that periods may overlap only for a correction that refers to the old invoice.

Update of 28 December 2026: migration 0009 refuses other overlaps, also for direct SQL and concurrent finalizations. A correction credits the old lines and charges the period again. See the [report](../../remediation/regression/F-09/CORRECTIONS-REPORT.md) for the rules and limits.

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.

## F-10

**All services share the owner account of the database** · Database accounts · found in the re-review of F-01 on 28 December 2026

Connect with the account of any service and switch off the triggers of `invoice`. The total of a final invoice can then be changed. The same way, 219 audit entries could be deleted and row-level security removed. With a trial account that does not own the tables, PostgreSQL refused all of these.

The [evidence and plan](../../remediation/regression/F-10/DATABASE-ACCOUNTS-PLAN.md) proposes one account per service first, and protected database functions for the API second.

Update of 28 December 2026: step 1 is implemented. API, worker and collector use accounts that own no tables. See the [report](../../remediation/regression/F-10/DATABASE-ACCOUNTS-REPORT.md) for the result.

Step 2 followed the same day: the API can no longer write the billing basis, the sources and the policies directly, or read token hashes. Database functions do this and check it. See the [second report](../../remediation/regression/F-10/PROTECTED-OPERATIONS-REPORT.md) for the result and the limits.

Two missing rights were found later the same day and corrected with a test each: the right to connect in a CloudNativePG cluster, and the right of the API to store quality alerts, found in the [update of the Docker Compose installation](../../remediation/regression/UPGRADE-CHECK-REPORT.md).

**Verified on 28 December 2026** in the Docker Desktop cluster of the owner, see the [cluster report](../../remediation/regression/CLUSTER-CHECK-REPORT.md) for the result and what it does not cover.
