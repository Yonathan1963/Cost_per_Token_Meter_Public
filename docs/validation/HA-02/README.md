# HA-02 · Controlled primary switchover

**PASS · 16 December 2026 · Single-host Kubernetes lab**

CloudNativePG promoted `ctm-pg-2` on request. The write service followed the new primary. The former primary rejoined as a standby and all three pod UIDs stayed unchanged. Three existing markers were readable on each instance after the switch.

[Validation overview](../README.md) · [Test matrix](../TEST-MATRIX.md) · [Lab environment](../test-environment/TEST-ENVIRONMENT.md) · [Previous test](../HA-01/README.md) · [Results summary](results-summary.txt)

> **Archive only.** No script execution is needed to verify these files. The switchover script requests a real promotion when its checks pass. The Windows setup script downloads and runs a plugin. Do not execute either as part of the documentation workflow.

## Objective and conditions

Verify that a planned database role change moves the ready write endpoint to the selected standby and restores two streaming quorum peers. The exercise used context `docker-desktop`, namespace `ctm-db-lab`, cluster `ctm-pg` and database `ctm`. The application revision was not recorded.

| Instance | Worker | Before | After |
| --- | --- | --- | --- |
| ctm-pg-1 | desktop-worker | Primary | Standby |
| ctm-pg-2 | desktop-worker2 | Standby | Primary |
| ctm-pg-3 | desktop-worker3 | Standby | Standby |

The preflight found three ready instances on separate workers. Both standbys reported a zero-byte replay gap at the sample. The only ready target of `ctm-pg-rw` was `ctm-pg-1`. The replacement UID of `ctm-pg-2` matched the outcome of HA-01.

## Historical procedure and scripts

1. [HA-02-NUR-LESEN.txt](HA-02-NUR-LESEN.txt) reads cluster and pod state, checks SQL roles, reads three existing probe schemas on each instance, and inspects the write endpoint and replay gaps.
2. [HA-02-CNPG-Windows.txt](HA-02-CNPG-Windows.txt) retrieves the Windows x64 plugin, checks the release digest and adds its directory to the session PATH. The recorded plugin version was 1.31.0, build 54fbfc4b2.
3. [HA-02-SWITCHOVER.txt](HA-02-SWITCHOVER.txt) checks the expected database system identifier, topology, markers, plugin and replication state. It submits one promotion request for `ctm-pg-2`, polls cluster status and EndpointSlices separately, then checks the peers and markers again.

These historical scripts depend on the original lab identifiers and pre-existing probe data. They do not provision a cluster or create the markers. For a separate experiment, use an isolated environment, verify a recovery path, and review the expected identities in a separate copy. Preserve the role and replay checks.

## Observations

| Milestone | Seconds from start of plugin invocation |
| --- | ---: |
| Promotion requested | 0.000 |
| New primary first observed | 3.241 |
| New ready write endpoint first observed | 3.464 |
| Three ready instances and two streaming quorum peers observed | 10.554 |

The timer includes plugin execution, polling intervals and query latency. The primary and endpoint queries ran sequentially. The difference between their observation times cannot establish a routing delay. The subsequent marker checks completed outside the timed sequence.

## Diagnostics and recovery

The plugin reported “Cluster has become unhealthy” during the transition. The final status was “Cluster in healthy state”. The recorded promotion time was 16:11:35 CET. The final sample showed the same WAL position on all instances. The reported replay lag times are recorded in the [summary](results-summary.txt).

If the promotion command fails or the 300-second observation window expires, inspect the current and target primary, ready endpoints, events and replication before taking further action. The script does not retry the promotion or switch back automatically. The new primary was retained for subsequent testing. Plugin files remained under LOCALAPPDATA in CTM-Lab.

## Evidence and limits

The summary was reconstructed from the German CTM project handbook v0.1.1, chapters 49–51, especially figure 46. No raw terminal transcript is included. The [checksums](SHA256SUMS) cover the five other files in this archive. They verify the packaged bytes, not historical execution.

There was no continuous write workload. This exercise cannot establish client write downtime, zero data loss or automatic failover behavior. Continuous backup was not configured at the recorded preflight.
