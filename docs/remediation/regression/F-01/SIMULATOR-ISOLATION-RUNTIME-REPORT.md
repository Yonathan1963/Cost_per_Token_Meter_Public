# Simulator isolation | Runtime acceptance report

**Result: PASS for isolated startup and four loopback protocols with push disabled.**
F-01 remains open. ADR-003-D and [ADR-003-E](../../decisions/ADR-003-E-simulator-database-isolation.md) remain PROPOSED. Activation remains blocked.

## Evidence scope

This report consolidates operator-supplied Windows console results from 4C.15A-R1 through 4C.15F.
The Docker context was desktop-linux on Linux Engine 29.10.1. The runtime test used one
standalone container and two rounds in the same process lifetime. The temporary container
was removed. Documentation checks can repeat the baseline and inspect the retained image.
The eight protocol observations are historical. See also the [offline report](SIMULATOR-ISOLATION-OFFLINE-REPORT.md).

## Existing installation

The baseline contained eight containers, six running and two exited, with zero reported restarts.
Both one-shot jobs reported unhealthy, exit code 0, OOMKilled false and no engine error.
Their data effects were outside this check. All seven application containers had one
CTM_DATABASE_URL and one CTM_BOOTSTRAP_TOKEN entry. Only the simulator had the two
selected push keys. Counts reveal neither values nor effective database identities.

| Observation | ID prefix | Compose image label prefix | Started or created (UTC, 2026-12-15) |
| --- | --- | --- | --- |
| Collector x2, migrate, seed, simulator, worker | 2cebf505fe0b | c8907607874c | Started 21:05 |
| API | e535a18ee569 | 5f634d0e4ec7 | Started 21:23 |
| Local tag cost-per-token-meter:local | 40a4694a9186 | N/A | Created 21:52 |

Neither application container image ID could be inspected locally. No OCI revision was
reported for the local tag or the seven application containers. The source revisions remain
unknown. Different identifier types can refer to related artifacts. The database image
38fc304aa5b1 was separately inspectable.

## Build and identity

| Item | Recorded value |
| --- | --- |
| Source commit | `4f1df3dcea5662a0b35a5d5b79c1649e75585bf1` |
| Candidate tag | `cost-per-token-meter:ctm-f01-15-4f1df3dcea56` |
| Build and candidate ID | `sha256:07fc16f726d00bd138cdcc6adea8038b3e36df35517d0029a6d19600f19a87ff` |
| Git archive SHA256 | `56535eb1c8a9e26d2ca67bc4cfe3b2c2ee3edbabb98d3f10dd714b262b01b890` |
| Dockerfile SHA256 | `0efcd02ce0c00c6d557293c32905fe63ad52e97622289c3cf9fade043c30aa4f` |
| .dockerignore SHA256 | `7a22e10a02cf9c6bbf77ae8ddc0a9a60669d796007e519aa05399123df3d6337` |
| pyproject.toml SHA256 | `cd1ada16a107a8cfc24edaefa1bba2487db0e6cfcf8eba784948cc087de6de4f` |

The Git archive contained 73 files. The Dockerfile referenced python:3.12-slim twice.
Eight project dependencies were declared. The build checked revision and archive labels.
The base image digest and resolved package set were not pinned by this evidence.
A future build may yield a different image.

## Configuration comparison

| Key | Existing simulator count | Committed Compose document | Standalone test count |
| --- | ---: | ---: | ---: |
| CTM_DATABASE_URL | 1 | 0 | 0 |
| CTM_BOOTSTRAP_TOKEN | 1 | 0 | 0 |
| CTM_SIM_API_URL | 1 | 1 | 0 |
| CTM_SIM_INGEST_TOKEN | 1 | 1 | 0 |

The document column counts keys after YAML merges, before interpolation or deployment.
The standalone test intentionally omitted push configuration. It checked the selected
environment names, network mode none, zero mounts, no host port bindings and a read-only
root filesystem. Creation requested one CPU, 256 MiB memory, a 64 PID limit, all capabilities
dropped, no new privileges, no restart and no image healthcheck. The test did not independently
measure every resource limit.

## 4C.15F protocol evidence

Container `baa9651fb8b2a8f09e1a352cb591fb2d092ca7bdbcf7a5225bf0d8a80b93ce63`
had run marker `a5e8750358634b35b85e6428dc888ea6`. The probe ran inside that container
against 127.0.0.1. Each round allowed up to ten attempts for the full sequence.

| Protocol | Port | Acceptance observation | Round 1 | Round 2 |
| --- | ---: | --- | --- | --- |
| Redfish | 18081 | HTTP 200 and JSON object at /redfish/v1 | PASS | PASS |
| DCGM | 18082 | HTTP 200 and DCGM_ marker at /metrics | PASS | PASS |
| Modbus TCP | 18083 | Function 3, one register, expected framing and byte count | PASS | PASS |
| SNMP UDP | 18084 | GET response, matching community, request ID and OID, zero error | PASS | PASS |

All eight checks passed. The simulator was running with zero restarts at the final check.
The script checked the container ID, name and run label before removing it and confirmed
its absence. Baseline checks passed again and the candidate tag retained its ID.

## Observation fingerprints

| Step | SHA256 |
| --- | --- |
| 15A-R1 container snapshot | `92a75af8091d6e447bf1e7ac5a63c9489f43308c0a04f36f42c36b5cd6facf36` |
| 15B-R1 job and partial image metadata | `1129abc0f15e01405c0b552be3f4eea2e9463757c6619dbdf6c0b2ba1f0d2175` |
| 15B.2 tag comparison | `5cc116e0456203ca63b596469a763eb58c58e6f01a9d6451b85012c2976f4a6c` |
| 15C environment key counts | `c68e004bf9057d4d5c4e6241b31e2a48ab6a21d46c0bc3e2d90798d849375124` |

## Remaining gates

The observations support the proposed forbidden database duty for these four paths.
No instrumentation counted attempted database connections. The run did not exercise
live push, outage recovery, sustained load, a deployed Compose stack, Helm token handling,
Kubernetes network policies or live PostgreSQL identities. Review those separately.
Keep activation blocked pending deployment and identity review.
