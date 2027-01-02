# Requirements by operating profile

[Validation overview](README.md) · [Test environment](test-environment/TEST-ENVIRONMENT.md) · [Test matrix](TEST-MATRIX.md) · [Findings](findings/FINDINGS.md)

**Evidence reviewed through 18 December 2026.** Choose the profile that matches the work you intend to run. The lab established a working configuration on one machine. No experiment systematically reduced CPU, memory or storage to find the lowest usable configuration.

| Profile | What to provision | What the evidence supports |
| --- | --- | --- |
| Local demo | Docker with Linux containers, Compose, local storage and a browser | A local stack and UI login were exercised on Windows. |
| Development | Git, the project dependencies and an isolated test database for database tests | Python 3.12 and PostgreSQL 16 were used in the lab. |
| HA validation lab | Three distinct worker placements, one control plane, storage for six claims and the operator | Logical worker loss and recovery were exercised on one physical host. |
| Production | Capacity and recovery targets derived from the intended workload | No production minimum or availability guarantee has been established. |

## Local demo

- **Operating system and software.** The tested Windows path uses Docker Desktop with WSL2 and Linux containers. Use the repository's Compose configuration. The demo uses simulated inputs. No physical NVIDIA GPU was required for the demonstrated UI workflow.
- **CPU and memory.** Earlier setup guidance used 2 GB of free memory as a starting point for the demo. This figure has not been validated as a minimum. No CPU floor was measured.
- **Storage.** Allow space for container images, database volumes and generated data. The observed free space on the host is an inventory reading, not a disk requirement.
- **Check.** With the default port mapping, confirm port 8080 is available. Start the stack using the project quickstart, inspect service health and verify login at `http://127.0.0.1:8080`. A successful login establishes basic access only.

## Development and isolated database tests

- **Operating system and software.** The host used Windows PowerShell 5.1, Git and Python 3.12.10. Install the development dependencies for the selected revision. Use a disposable PostgreSQL database for integration tests and a role with the privileges required by those tests.
- **CPU, memory and storage.** No minimum was measured. Budget separately for the checkout, dependency environment, image cache, database, temporary worktrees and test output. Concurrent runs need separate resources.
- **Reproduction.** The [HA-07.1z61 report](HA-07/HA-07.1z61/README.md) lists the exact image IDs and source revision required by that runner. It uses Docker context `desktop-linux` and creates temporary containers. Kubernetes is not needed for this runner.
- **Check.** Verify the revision and images before execution. Inspect the final reconciliation, lock count and cleanup output. The runner stages experimental database checks, so record the application revision and the lab additions separately.

## HA validation lab

### Topology and tools

The tested setup used Windows 11 Pro, Docker Desktop with WSL2, Kubernetes context `docker-desktop`, kubectl, Helm, CloudNativePG and the CNPG CLI. See the [version inventory](test-environment/TEST-ENVIRONMENT.md) for the observed versions. Compatibility with earlier versions was not tested.

The lab manifest requires distinct hostnames for the three database pods. Its node affinity selects `desktop-worker`, `desktop-worker2` and `desktop-worker3`. Reusing the manifest on a differently named cluster requires adjusting those selectors. The operator ran three replicas. The PostgreSQL cluster used one primary and two standbys with synchronous replication configured as ANY 1.

### Database resource budget

These values come from the lab manifest for the three PostgreSQL instances. The storage check also observed six bound claims using the standard storage class.

| Resource | Per database instance | Three instances |
| --- | ---: | ---: |
| CPU request | 500 millicores | 1.5 CPU cores |
| Memory request | 1 GiB | 3 GiB |
| Memory limit | 2 GiB | 6 GiB combined limits |
| Data volume claim | 20 GiB | 60 GiB |
| WAL volume claim | 5 GiB | 15 GiB |
| Total requested volume capacity | 25 GiB | 75 GiB |

Each eligible worker needs enough allocatable capacity for its own pod. The 3 GiB requested and 6 GiB combined limits describe the same three instances and must not be added together. The 75 GiB is logical claim capacity. It does not measure physical disk consumption or provide a free-space threshold.

Allow additional resources for the control plane, node services, operator, networking, test clients, images, logs and recovery work. Docker reported 24 logical CPUs and 13.46 GiB of memory shared across the environment. The host had 32 GiB installed. Neither value establishes a minimum.

### Before a disruptive test

1. Confirm the Docker and Kubernetes contexts identify the disposable lab. Check node readiness, actual pod placement, operator leadership and the current primary.
2. Confirm all three database instances are ready, both replication streams are healthy, the write endpoint targets the primary and all six claims are bound.
3. Verify a recoverable backup, a tested restore procedure and a way to restart the affected worker. Keep the write acknowledgements outside the worker being stopped.
4. After recovery, reconcile acknowledged IDs and unknown outcomes separately. Record the observed roles, replication state and remaining test resources.

All four logical nodes shared one physical host. The exercise cannot establish resilience to physical host loss, independent storage failure or a site outage.

## Production planning

Select infrastructure only after defining the target workload and acceptance criteria. The following are planning recommendations. They have not been validated as production sizing limits.

| Decision | Evidence to collect before deployment |
| --- | --- |
| CPU and memory | Peak ingestion, concurrent billing and reporting, connection counts, resource peaks and remaining capacity during failure |
| Storage | Daily data and WAL growth, retention, indexes, backups, restore workspace, write latency and available capacity |
| Platform | Supported OS and component versions, upgrade tests, failure domains and storage behavior during node loss |
| Recovery | Agreed recovery time and data loss objectives, tested restores, end-to-end write recovery and reconciliation of uncertain commits |
| Billing correctness | Regression tests against the intended release, including overlapping usage sources, late corrections and historical invoice evidence |

The [findings register](findings/FINDINGS.md) tracks the risks and their corrections. Overlapping token sources are now counted once or held (F-01). Read the remaining limits in the [regression reports](../remediation/regression/README.md) before relying on these results for billing.
