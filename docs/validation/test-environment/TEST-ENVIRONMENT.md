# Cost per Token Meter validation environment

**Inventory date** 18 December 2026 · **Sources** DOC-01, DOC-01a and DOC-02a

The lab ran on one Windows host. It supported two distinct test setups. The high-availability tests used Kubernetes. The invoice integrity tests used a temporary PostgreSQL container. Both shared the same physical host and its failure risks.

[HA-07.1z61 invoice integrity report](../HA-07/HA-07.1z61/README.md) · [Recorded results](../HA-07/HA-07.1z61/results-excerpt.txt)

## Physical host

| Component | Observed configuration |
| --- | --- |
| Operating system | Windows 11 Pro, 64-bit, build 10.0.26200.10251 |
| Processor | AMD Ryzen AI 9 HX 370 with Radeon 890M, 12 cores, 24 logical processors |
| Installed memory | 32 GiB across two 16 GiB Micron Technology modules |
| Windows-reported physical memory | 27.62 GiB from Win32_ComputerSystem.TotalPhysicalMemory |
| Graphics | AMD Radeon 890M Graphics, driver 32.0.32031.5009 |
| Internal storage | WPBSN4M8-2TGP NVMe SSD, 1,907.73 GiB |
| System volume | C: NTFS, 1,906.22 GiB total, 740.03 GiB free at inventory time |
| Virtualization | Windows reported a hypervisor present |

The inventory did not establish the cause of the 4.38 GiB difference between installed and Windows-reported memory. Docker reported its own resource view below. These figures describe overlapping resources and must not be added together.

Windows reported a CPU MaxClockSpeed field of 2,000 MHz. This inventory value does not establish peak boost frequency or clock speed during testing. The NVIDIA utility `nvidia-smi` was unavailable. The results provide no measurement of physical NVIDIA GPU workloads.

## Runtime and tooling

| Component | Observed version or setting |
| --- | --- |
| Windows PowerShell | 5.1.26100.10248 |
| WSL | 3.0.5.0, kernel package 6.18.58.1-1 |
| Docker Desktop application | Version not independently verified |
| Docker Desktop CLI plugin | 4.102.0 |
| Docker CLI / Engine | 29.10.1 / 29.10.1 |
| Docker context | `desktop-linux` |
| Docker-reported resources | 24 CPUs and 14,450,388,992 bytes of memory (13.46 GiB) |
| Docker kernel | 6.18.58.1-microsoft-standard-WSL2 |
| Docker Compose | v5.8.1 |
| Host Python | 3.12.10 |
| Git for Windows | 2.55.0.windows.5 |

## HA-06 · Kubernetes failover

| Component | Observed configuration |
| --- | --- |
| Kubernetes context | `docker-desktop` |
| kubectl / API server | v1.36.1 / v1.36.1 |
| Kustomize / Helm | v5.8.1 / v4.3.3+gcd79a89 |
| Nodes | One control-plane node and three workers, all Ready at inventory time |
| Node OS / runtime | Debian GNU/Linux 13 (trixie), containerd 2.3.1 |
| CloudNativePG | Operator and CLI 1.31.0, chart 0.30.0, Helm revision 4 |
| Operator placement | Three replicas, one per worker |
| PostgreSQL | 16.16, one primary and two standbys across three workers |
| Synchronous replication | ANY 1, required durability, failoverQuorum disabled |
| Storage | Per instance, 20 GiB data PVC and 5 GiB WAL PVC, standard storage class, ReadWriteOnce |

HA-06.7 placed the database primary and operator leader on the same worker before stopping it. The lab observed a new operator leader, promotion of a standby and recovery to three ready instances. All three instances subsequently matched all 1,175 acknowledged probe IDs and server IPs. The 25 attempts with unknown client outcomes were absent from all three at verification time.

This exercise covers loss of a logical worker. It does not establish resilience to physical host loss, independent disk failure, control-plane loss or a site outage. The logical backup and isolated restore exercise did not test continuous backup or point-in-time recovery.

### Kubernetes configuration artifacts

The original laboratory configuration files are preserved
with SHA256 checksums and a description of their deployment
assumptions, scheduling constraints and resource requests.

- [CloudNativePG and PostgreSQL HA laboratory configuration](kubernetes/README.md)

The archived operator values correspond to the baseline
configuration before the startup probe and TLS initialization
experiments. Refer to the HA-06 troubleshooting report for
the subsequent changes.

## HA-07.1z61 · Invoice integrity

The runner used synthetic data, an isolated PostgreSQL 16.16 container and a client sharing its network namespace. The test role had neither superuser privileges nor permission to bypass row-level security. The runner added a preview of migration 0003 and lab-specific checks to the committed application sources.

| Reference | Revision |
| --- | --- |
| Application source required by the runner | `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e` |
| Commit publishing the report and runner | `402b4b0` |

The runner checks HEAD before starting. To reproduce the run, keep the published script outside the source checkout and execute it from a separate worktree at the required application revision. The [report](../HA-07/HA-07.1z61/README.md) lists the required local image IDs and migration checksum.

The final read-only reconciliation found 31 final invoices, 31 recorded transitions and 31 snapshots with matching ID sets. This check covers the stored records in that run. It does not resolve overlapping usage sources (F-01) or establish production billing accuracy.

## Requirements and measurement limits

This inventory describes one tested configuration. The team did not vary CPU, RAM or storage systematically to establish minimum requirements. Free disk space, node readiness and throughput are observations from individual runs. The Docker resource figures apply to the shared environment, not to each node. Production sizing requires a representative workload and separate failure domains.
