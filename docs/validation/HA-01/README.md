# HA-01 · Replica replacement and storage persistence

**PASS · 16 December 2026 · Single-host Kubernetes lab**

CloudNativePG replaced the standby pod `ctm-pg-2` on the same worker. The new pod used the original data and write-ahead log (WAL) volumes. All nine marker comparisons passed before and after the eviction. The primary remained `ctm-pg-1` at the recorded checks.

[Validation overview](../README.md) · [Test matrix](../TEST-MATRIX.md) · [Environment](../test-environment/TEST-ENVIRONMENT.md) · [Results summary](results-summary.txt)

> **Historical scripts.** Reading this report requires no cluster access. The eviction script submits a real Kubernetes eviction as soon as its preconditions pass. It has no preview switch. Do not execute it against a current cluster to verify this archive.

## Test question

Can a standby pod be replaced while retaining both storage bindings, restoring two streaming quorum standbys and preserving the three committed test markers on every instance?

| Instance | Worker | Role during the test | Marker checks before / after |
| --- | --- | --- | --- |
| ctm-pg-1 | desktop-worker | Primary | 3/3 and 3/3 |
| ctm-pg-2 | desktop-worker2 | Standby selected for replacement | 3/3 and 3/3 |
| ctm-pg-3 | desktop-worker3 | Other standby | 3/3 and 3/3 |

The Kubernetes context was `docker-desktop`, the namespace was `ctm-db-lab`, the cluster was `ctm-pg` and the database was `ctm`. The application commit for this infrastructure exercise was not recorded. The linked environment inventory was collected later.

## Recorded procedure

1. Confirm three ready instances on distinct workers. Check the current and target primary, pod labels and SQL recovery state. Read each of three marker values on each instance. Require both named standbys to report streaming and quorum.
2. Record the target pod UID, the two bound persistent volume claim (PVC) UIDs and their persistent volume (PV) names. Recheck the target role and UID immediately before requesting the eviction.
3. Submit one policy/v1 eviction with UID and resource version preconditions. Kubernetes returned HTTP 201. This acknowledged the request. Replacement readiness was checked separately.
4. Poll for a different pod UID and a Ready condition. Then check three ready instances and both quorum streams. Repeat the role, placement, marker and storage checks.

## Observations

| Event | Elapsed from the same request |
| --- | ---: |
| Eviction request started | 0 s |
| Replacement first observed Ready | 12.768 s |
| Three ready instances and two quorum streams observed | 13.125 s |

The client polled pod readiness about every two seconds and queried replication afterwards. The 357 ms difference is the interval between observations. It does not measure replication catch-up time. The final marker comparison followed the timed observations.

The replacement had a new UID. The other two pod UIDs stayed unchanged. Both target PVC UIDs and PV names matched the baseline. The [results summary](results-summary.txt) records the identifiers and the scope of the comparison.

## Archive and prerequisites for a separate experiment

| File | Purpose |
| --- | --- |
| [HA-01-NUR-LESEN.txt](HA-01-NUR-LESEN.txt) | Read-only PowerShell preflight using kubectl and SQL queries |
| [HA-01-REPLIKA-AUSTAUSCH.txt](HA-01-REPLIKA-AUSTAUSCH.txt) | Mutating PowerShell procedure for the historical standby |
| [SHA256SUMS](SHA256SUMS) | SHA-256 values for the four other files in this directory |

The scripts are preserved as supplied in the lab materials. Neither creates the marker tables. They expect three existing schemas named `ha_probe_<id>`, each with one matching marker in its probe table. They also require permission to read cluster resources and run psql in the database pods. The eviction procedure additionally requires permission to request eviction.

For a new experiment, use an isolated lab and a separate reviewed script copy. Establish fresh markers and record the actual resource identities and storage naming convention. Preserve the role, UID, resource version and disruption checks. Historical identifiers are expected to fail after replacement. Never bypass these checks to force a rerun.

## Failure handling and cleanup

If the request is rejected or its outcome is uncertain, inspect the target UID, events, disruption budget and current cluster state before deciding what happened. Do not force deletion. The script uses observation thresholds of 300 and 420 seconds from a common start. A timeout requires inspection and does not undo an accepted eviction.

CloudNativePG recreated the standby. The procedure retained both claims and the marker tables for later checks. It did not delete volumes or stop a worker.

## Limits and provenance

This was a controlled standby eviction without continuous application traffic. It did not establish application downtime, zero recovery point objective, full database equality or recovery from a physical disk or host failure.

The result was reconstructed from the German CTM project handbook v0.1.1, chapters 47–48, including figure 43. The original terminal transcript was unavailable for this package. The checksums describe the archived files and do not authenticate the historical execution.
