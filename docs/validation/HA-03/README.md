# HA-03 — Marker restore and automatic primary failover

[Validation overview](../README.md) · [Test matrix](../TEST-MATRIX.md) · [Environment](../test-environment/TEST-ENVIRONMENT.md) · [Previous test](../HA-02/README.md)

**Historical lab result — PASS, 16 December 2026.** CloudNativePG promoted ctm-pg-1 after the PostgreSQL process on ctm-pg-2 stopped. All three marker rows were readable on each of the three instances after recovery.

> **Archive only.** The primary-stop script interrupts the active database. Do not execute these files during documentation review. The scripts assume a specific disposable lab, existing helper functions and prior test state. Never point them at production.

## Scope and evidence

This reconstruction follows the Cost per Token Meter handbook v0.1.1, chapters 52–54 and figure 49. The [result summary](results-summary.txt) records observations from that run. The archive contains the original script texts and a [checksum manifest](SHA256SUMS). The raw terminal transcript and database dump are excluded. The application revision at test time was not recorded.

The Kubernetes context was docker-desktop, namespace ctm-db-lab, cluster ctm-pg. HA-02 had placed the primary on ctm-pg-2. No worker was stopped in HA-03.

## HA-03.1 — Preflight

[Read-only checks](HA-03-NUR-LESEN.txt) covered the primary, replicas, writer endpoint and three markers across three instances. All nine marker checks passed. Synchronous replication required ANY 1. The failoverQuorum setting was false. The recorded failover delay was zero and the lease duration was 15 seconds. The switchover and stop delays of 3,600 and 1,800 seconds apply to different phases.

## HA-03.2 — Isolated restore

[Marker restore script](HA-03-Marker-Restore.txt) exported the three marker schemas from ctm-pg-2 to a local logical archive. An isolated postgres:16-alpine container with networking disabled restored it using pg_restore --no-owner --no-acl. Each schema contained its expected single row. Cleanup stopped the disposable container.

The dump stayed on the same host. This check covers marker recovery only. Full database recovery, ownership, permissions, host loss and point-in-time recovery remain outside its scope.

## HA-03.3 — Automatic failover

[Primary-stop script](HA-03-PRIMARY-STOP.txt) requested an immediate PostgreSQL stop at 16:23:03 CET. The HA-03-attempt.txt file beside the archive guards against repeated attempts. After an unexpected outcome inspect cluster state and events before any further action. Preserve the guard file.

| Seconds since request | First observed state |
|---:|---|
| 0.00 | Stop requested on ctm-pg-2 |
| 3.25 | Target changed to ctm-pg-1 |
| 8.74 | Current primary changed to ctm-pg-1 |
| 11.41 | ctm-pg-rw pointed to ctm-pg-1 |
| 24.94 | Three instances ready |
| 27.04 | Second successful stability check |

FailingOver and FailoverTarget events documented automatic selection. The former primary showed a startup probe HTTP 500 and BackOff during recovery. All three pods ended running. The former primary showed a cumulative restart count of two.

The final checks compared the lease holder, writer endpoint and primary, checked both quorum streams and repeated the nine marker checks. Polling timestamps describe observed cluster state. Without continuous client writes, the test cannot establish client downtime or zero loss of acknowledged writes.

## Verify the archive

From this directory, use sha256sum -c SHA256SUMS where available. The manifest covers five files. Verification requires no cluster connection.
