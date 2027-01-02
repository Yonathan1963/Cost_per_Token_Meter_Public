# HA-04 — Automatic failover during worker loss

[Overview](../README.md) · [Test matrix](../TEST-MATRIX.md) · [Lab environment](../test-environment/TEST-ENVIRONMENT.md) · [HA-03](../HA-03/README.md)

**PASS · 16 December 2026.** CloudNativePG promoted ctm-pg-2 on desktop-worker2 while desktop-worker, which hosted ctm-pg-1, was still stopped. The lab confirmed takeover before requesting a restart of the original worker.

Sources include the Cost per Token Meter handbook v0.1.1, chapters 55–58, figure 53 and the [original PowerShell script](HA-04-Worker.txt). The [results summary](results-summary.txt) is a retrospective record. The application revision was not recorded.

> **Archive only. Do not execute the script during review.** It sends SIGKILL to a Docker container representing an entire Kubernetes worker. Its identifiers and recovery procedure are specific to this disposable lab.

## HA-04.1 — Identify the failure domain

The cluster ctm-db-lab/ctm-pg ran in the docker-desktop Kubernetes context. All three instances initially shared timeline 3 and WAL position 0/E008A78. The operator ran on desktop-worker3.

Docker and Kubernetes agreed on the target worker address. The lab matched the full container ID against the kind network. The worker used kindest/node:v1.36.1 with automatic removal disabled. Its writable /var volume held the local data and WAL directories. The storage reclaim policy was Delete. Recovery required preserving the original worker and both claims.

## HA-04.2 — Observe takeover

The script recorded an attempt marker, stopped the worker and polled cluster state. Its observation window was 150 seconds plus time spent in outstanding calls. Figure 53 reports these samples relative to the stop request.

| Elapsed | Observation |
|---:|---|
| 0.00 s | Worker stop requested |
| 43.14 s | Node Ready condition Unknown and no ready write endpoint |
| 61.81 s | New primary ctm-pg-2 observed |
| 67.06 s | Read-write endpoint pointed to ctm-pg-2 |
| 67.49 s | Takeover confirmed with the original worker still stopped |

## HA-04.3 — Verify return

The restart attempt in the finally block depended on a running PowerShell session and a reachable Docker Engine. A separate timer started **after docker start completed**. Return checks passed 47.36 seconds later. The original worker was running, both claims were bound, the lease matched the primary and all nine marker checks passed.

If a run is interrupted, inspect the container, node, cluster, pods and events before recovery. Preserve HA-04-attempt.txt. Do not rerun the outage script, remove the worker, delete claims or reset the cluster.

## Interpretation and verification

All workers shared one Windows host. The Compose application used a separate database. No client writes were attempted through ctm-pg-rw. The observations establish worker-level takeover and marker persistence. Client write interruption, general data loss and physical host failure remain unmeasured. Continuous backup was disabled and the preceding marker export covered only three schemas.

The [SHA256 manifest](SHA256SUMS) covers the report, summary and original script. Verify with sha256sum -c SHA256SUMS from this directory where available. No cluster connection is required.
