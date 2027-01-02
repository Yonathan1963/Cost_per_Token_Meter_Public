# Cost per Token Meter validation

This directory records what the project team tested, how to repeat the tests and which questions remain open. The December 2026 runs covered two different setups on one Windows host.

| Question | Evidence | Scope |
| --- | --- | --- |
| What happened when the worker hosting both leaders stopped? | [HA-06 failover summary](test-environment/TEST-ENVIRONMENT.md) | Kubernetes on Docker Desktop, three workers |
| Did each final invoice have exactly one recorded transition and one snapshot? | [HA-07.1z61 report in German](HA-07/HA-07.1z61/README.md) · [Results excerpt](HA-07/HA-07.1z61/results-excerpt.txt) | Temporary PostgreSQL database with additional lab checks |
| Which hardware, versions and resource limits were observed? | [Test environment](test-environment/TEST-ENVIRONMENT.md) | Inventory from 18 December 2026 |

## Historical validation reports

The following reports document individual laboratory experiments, including test procedures, observations, limitations and available supporting scripts.

| Test ID | Validation report | Result |
| --- | --- | --- |
| HA-01 | [Replica Replacement and Storage Persistence](HA-01/README.md) | PASS |
| HA-02 | [Controlled Primary Switchover](HA-02/README.md) | PASS |
| HA-03 | [Marker Restore and Automatic Primary Failover](HA-03/README.md) | PASS |
| HA-04 | [Automatic Failover During Worker Loss](HA-04/README.md) | PASS |
| HA-05 | [Client Writes During PostgreSQL and Worker Failures](HA-05/README.md) | PASS |
| HA-06 | [Operator and Database Availability](HA-06/README.md) | 6 PASS / 1 FAIL |
| HA-07 | [Invoice Integrity and Validation History](HA-07/history/README.md) | 6 PASS / 7 FAIL / 1 PARTIAL |

## Kubernetes laboratory configuration

The original CloudNativePG operator Helm values and PostgreSQL
cluster manifest are available together with their configuration
history, resource requirements and SHA256 checksums.

- [Kubernetes HA laboratory configuration](test-environment/kubernetes/README.md)

The archived baseline predates the subsequent operator startup
probe and TLS initialization changes documented in HA-06.

## System requirements

The [System Requirements](REQUIREMENTS.md) document describes four operating profiles covering local demonstration, development, high-availability validation and production planning.

It distinguishes observed hardware configurations, configured resource requests, operational prerequisites and recommendations that require further validation.

The documented laboratory configuration does not establish universal minimum hardware requirements or production capacity guarantees.

## Validation test matrix

The [Validation Test Matrix](TEST-MATRIX.md) provides a consolidated overview of test objectives, preconditions, procedures, expected behavior, observed results and supporting evidence.

The matrix covers recovery, storage, high availability, client behavior, billing integrity and concurrency. Historical failures remain visible even when subsequent mitigation trials succeed.

Each test references the relevant findings where applicable. The matrix is updated as additional evidence becomes available.

## Findings and remediation

The [Findings Register](findings/FINDINGS.md) documents identified defects, operational risks, reproduction steps, tested mitigations and remaining verification requirements.

Each finding has a unique identifier, a severity assessment and an evidence-based status. Laboratory mitigation results are tracked separately from implementation and production verification.

All ten findings are corrected in the application. The [regression reports](../remediation/regression/README.md) contain the repeated tests, the [decision index](../remediation/decisions/README.md) the reasons for the chosen design.

## High availability and data integrity

In HA-06.7, the team placed the PostgreSQL primary and the CloudNativePG operator leader on the same worker. When that worker stopped, another operator took leadership and a standby became primary. All three database instances eventually returned to Ready.

The client recorded 1,175 acknowledgements across 1,200 write attempts. All three instances matched every acknowledged ID and server IP. The remaining 25 attempts had unknown outcomes at the client. None of those IDs appeared on any instance during verification.

This exercise covered loss of one logical worker. All nodes shared a physical host. Physical host failure, independent storage failure and site loss remain outside the scope of this result.

## Invoice integrity

HA-07.1z61 used synthetic data. A second session read the final database state in a single read-only transaction. It found 31 final invoices, 31 recorded transitions and 31 snapshots. The three sets of invoice IDs matched exactly.

For each invoice, the test checked that the line amounts summed to the header total, a finalization timestamp existed, the snapshot parsed as a JSON object and its SHA-256 digest matched the stored payload. The runner added a preview migration and experimental database checks in stages. The result applies to that lab run and does not establish that the released application enforces every check.

### Lock contention and retries

After an intentional meter lock timeout, one retry succeeded in four cases where the writer released the lock. In four other cases the writer held the lock across both attempts. Each invoice remained a draft without a snapshot. Later requests finalized those drafts exactly once. Duplicate requests left the timestamps and snapshots unchanged.

The separate load comparison rolled back each trial finalization. Both strategies completed 160 of 160 requests on the first attempt. No retry occurred in those windows, so the comparison cannot estimate how often a retry would recover a timeout under normal load.

### Finding F-01 · Overlapping usage sources (closed on 28 December 2026)

Gateway totals and request rollups can include the same tokens. In a synthetic full-overlap case, 100 unique tokens contributed 200 billed tokens. An invoice can therefore match its line items and still overcharge. The application now counts such work once or holds it until an operator decides. See the [integration report](../remediation/regression/F-01/BILLING-BASIS-REPORT.md) and the remaining limits there.

## Reproduce HA-07.1z61

1. Review the [lab report](HA-07/HA-07.1z61/README.md) and [PowerShell runner](HA-07/HA-07.1z61/HA-07-1z61-Gesamtabgleich.txt) before execution. Check the local Docker image IDs and the [file checksums](HA-07/HA-07.1z61/SHA256SUMS).
2. Keep the report and script available in the documentation checkout. The runner requires the exact application revision below. From the repository root, create a separate worktree at an unused path.

   ```powershell
   git worktree add --detach ../ctm-ha071z61 e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e
   Set-Location ../ctm-ha071z61
   ```

3. In Windows PowerShell, paste the reviewed runner contents from the documentation checkout while the application worktree is the current directory. The runner starts temporary containers and uses synthetic data.
4. Compare the two `audit61` lines, the final advisory lock count and the completion status with the [recorded output](HA-07/HA-07.1z61/results-excerpt.txt). Check the container cleanup message separately. The published excerpt ends at the test verdict.

## Interpreting the evidence

The [environment inventory](test-environment/TEST-ENVIRONMENT.md) describes the tested machine. Hardware minima and production sizing have not been established. A passing lab result applies only to its listed scenarios, code revision and configuration.

Future reports should include the tested revision, setup, failure or workload introduced, expected and observed behavior, cleanup checks and unresolved findings. Link each report here once its evidence is available.
