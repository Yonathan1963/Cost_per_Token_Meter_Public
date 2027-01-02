# Kubernetes high availability laboratory configuration

[Validation overview](../../README.md) · [Test environment](../TEST-ENVIRONMENT.md) · [Test matrix](../../TEST-MATRIX.md) · [System requirements](../../REQUIREMENTS.md)

These two files preserve the December 2026 laboratory baseline. The operator values describe the three-replica configuration used before the startup changes in Helm revisions 3 and 4. Review the environment-specific settings before using either file in an isolated lab.

## Configuration artifacts

| File | Purpose |
|---|---|
| [CTM-CNPG-HA-Labor.yaml](CTM-CNPG-HA-Labor.yaml) | Helm values for cnpg/cloudnative-pg chart 0.30.0 |
| [CTM-PG16-HA-Labor.yaml](CTM-PG16-HA-Labor.yaml) | CloudNativePG Cluster resource for PostgreSQL 16.16 |
| [SHA256SUMS](SHA256SUMS) | Checksums for this README and both original files |

## Topology and scheduling

Docker Desktop with WSL2 hosted Kubernetes 1.36.1 with one control plane and three workers on one physical Windows host. Both configurations select desktop-worker, desktop-worker2 and desktop-worker3 by hostname. Required pod anti-affinity separates replicas of each workload. An operator and a database instance can share a worker.

The operator release cnpg ran in cnpg-system. The database cluster ctm-pg ran in ctm-db-lab. The local Compose application used a separate database.

## CloudNativePG 1.31.0 operator

The values request three replicas, each with 100m CPU and 256 MiB memory. Rolling updates use maxSurge 0 and maxUnavailable 1. The PodDisruptionBudget sets minAvailable to 2. Three eligible workers are required for all three replicas to be scheduled.

| Helm revision | Laboratory change |
|---|---|
| 2 | Three operator replicas distributed across workers |
| 3 | Increased startup probe failure threshold |
| 4 | Added an init container to check TLS connectivity to the Kubernetes API |

Revisions 3 and 4 require additional configuration. See [operator troubleshooting](../../HA-06/DEBUGGING.md), [historical scripts](../../HA-06/SCRIPTS.md) and [finding F-08](../../findings/FINDINGS.md#f-08).

## PostgreSQL cluster

The manifest bootstraps database ctm with owner ctm. It specifies three instances, 200 maximum connections and 256 MiB of shared buffers. Synchronous replication requires one acknowledgement using ANY 1. Primary updates use an unsupervised switchover.

| Resource | Per instance | Three instances |
|---|---:|---:|
| CPU request | 500m | 1500m |
| Memory request | 1 GiB | 3 GiB |
| Memory limit | 2 GiB | 6 GiB |
| Data volume | 20 GiB | 60 GiB |
| WAL volume | 5 GiB | 15 GiB |

The six claims request 75 GiB in the standard storage class. Allow additional capacity for the operator, Kubernetes, container runtime, host and test clients. These figures describe this lab configuration and do not establish minimum hardware requirements.

## Reproduction and limits

Check the Kubernetes context, namespace permissions, worker names, storage class, reclaim policy, backups and recovery plan. The Helm values require the matching chart. The Cluster resource requires the operator and its custom resource definitions. The baseline does not configure continuous backup or point-in-time recovery.

The experiments covered [worker recovery](../../HA-04/README.md), [client writes](../../HA-05/README.md) and [combined leader loss](../../HA-06/README.md). Physical host failure, zone failure and regional outages remain untested. Synchronous replication cannot replace independent backups. Historical fault-injection scripts can interrupt services. Keep them out of production.

## Historical script compatibility

Eleven archived HA-06 PowerShell scripts reference the operator
configuration through a relative path in their working directory.

The original laboratory working directory contained a local copy
of `CTM-CNPG-HA-Labor.yaml`.

The version-controlled reference is now located at
`docs/validation/test-environment/kubernetes/CTM-CNPG-HA-Labor.yaml`
relative to the repository root.

For an independent reproduction, review the script and its working
directory assumptions. Where required, provide a verified copy of the
configuration in a separate laboratory working directory or adapt
the path in a separate working copy of the script.

Preserve the archived scripts and their original checksums.

The PostgreSQL cluster manifest is retained alongside the operator
configuration. The archived text scripts examined during the
documentation audit did not reference its filename directly.

Before reproducing historical experiments, verify cluster identity,
worker placement, storage persistence, operator revision and recovery
procedures. Several scripts intentionally interrupt services or
change the laboratory deployment.

## Offline verification

Run `sha256sum -c SHA256SUMS` from this directory where available. No cluster connection is required. Both YAML files retain their original bytes.
