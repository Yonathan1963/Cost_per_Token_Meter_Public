# ADR-003-E - Isolate the Compose simulator from database configuration

> Historical design record. What the application does today is in the [decision index](README.md).

**Status** PROPOSED. Review draft for F-01, step 4C.14E. No activation.
[ADR-003-D](ADR-003-D-provenance-based-configuration-binding.md) remains PROPOSED.

## Context

At revision `f8dc8c7ccda389df436a2b25cfeee8653868fb65`, the simulator can inherit
the shared database declaration through both the service and environment merge
paths. One declaration can reach multiple consumers. D18 passed its structural
check and correctly blocked activation with UNRESOLVED_SOURCE. The current
reviewed need remains unresolved pending a separate decision and implementation.

The CLI imports shared settings before command dispatch. Constructing those
settings looks up CTM_DATABASE_URL even when absent and permits a fallback.
The CLI also imports ctm.db and calls close_pool after a normal command return.
The forced-return test reached this cleanup without opening a pool. An exception
from serve bypassed that code in the tested path.

## Options and recommendation

| Option | Effect | Assessment |
| --- | --- | --- |
| A. Remove Compose database inputs alone | Limits inherited configuration | Leaves the settings lookup, fallback and cleanup dependency |
| B. Provision a dedicated simulator login | Supports a future demonstrable database operation | Adds credential and permission management without an observed need |
| C. Separate simulator configuration and cleanup, then remove Compose database inputs | Keeps simulation independent of database settings and credentials | Recommended. Requires CLI and deployment regression tests |

## Proposed decision

Choose C. Give the simulator an explicit allowlist of required settings, including
logging and protocol ports. Load database settings only for commands that need
them. Preserve pool cleanup for existing database consumers. Remove inherited
database inputs from both Compose paths without changing other consumers.
Check image defaults and overrides as well. An empty URL can still trigger a
fallback. Do not provision a simulator PostgreSQL login or mount database secrets.

Keep optional authenticated API ingestion separate. Review its token scope,
delivery and rotation independently. No database credential may substitute for
the API token. Revisit this decision if a future simulator feature needs SQL.

## Evidence at the pinned revision

Windows Python 3.12.10. The isolated probes used temporary committed sources,
synthetic inputs, blocked socket and thread operations, and simulated drivers.
The 14 rows include repeated recovery controls. Each group ran twice.

| Group | Rows | Observation | SHA256 |
| --- | ---: | --- | --- |
| 14C-R1 | 4 | Startup reached the wait loop with four or five simulated targets. One URL lookup. Forced return imported db and called close_pool. | `22eecfe0a08afaebb223c22d116f1a94cf64ae528e8df7dd256a6ed255ce45b7` |
| 14D.2-R1 | 5 | Redfish, DCGM, Modbus and SNMP response paths plus Redfish recovery. No observed db calls. | `0ee2ff8b9657ca6b11f2fa15ca77e7006faff2b039336f9656ff241060c41551` |
| 14D.3 | 5 | Mock HTTP success, transport failure, status failure, rollover and recovery. No observed db calls. | `49674462a74a887ff2e8c25c87efff88bfb966686f43e68ae3702212e986ce25` |

14D.4 aggregate SHA256 `7a2dd4da7928ff369e50786a18c476f12270fedbbf27114cf0c7f8f7e226261d`.

The probes did not run live listeners, UDP transport, real HTTP delivery,
database sessions or a deployed Compose stack. They do not prove runtime
identity, effective privileges or the absence of all possible connection paths.

## Implementation and acceptance gates

1. Independently review and pin the proposed forbidden duty. Keep activation
   blocked during migration. An inherited URL under a forbidden policy must
   produce UNEXPECTED_DATABASE_BINDING, as in D07.
2. Verify simulator startup, normal return and error paths with no database
   settings lookup, implicit fallback, db import, pool or raw connection.
   Include invalid unrelated pool settings and a synthetic URL sentinel.
3. Recheck both Compose merge paths and effective inputs. Verify all other
   services and administrative commands retain their reviewed behavior.
4. Repeat handler and push tests. Retain the old startup trace as historical
   evidence and review changed expectations explicitly. Re-run D01-D18 with
   a separate current-state D18 fixture and preserve the original baseline.
5. Require separate deployment and live identity review before activation.
   Keep F-01 open. If isolation regresses, block rollout and restore the prior
   reviewed revision in isolation pending review.

## Separate open finding - Simulator push delivery gap

During 14D.3 the mock rejected attempts 0, 1 and 2 for one minute. After the
clock advanced, attempt 3 succeeded for a different minute. No retry of the
earlier payload occurred in the remaining observation window. This may leave
usage incomplete. Actual billing impact and permanent loss were not measured.

Track delivery reliability separately. Define retry retention, bounded backlog,
restart behavior, duplicate suppression and visible gap reporting. Test an
outage across minute boundaries and an ambiguous acknowledgement before
claiming lossless delivery. This observation alone provides no reason for a
simulator database login.

## Isolated runtime evidence at 4f1df3d

The [runtime acceptance report](../regression/F-01/SIMULATOR-ISOLATION-RUNTIME-REPORT.md)
records the 4C.15F test of the candidate built from commit
`4f1df3dcea5662a0b35a5d5b79c1649e75585bf1`. The CLI and Compose changes implement
option C for simulator startup and configuration. The existing simulator still had
both database and bootstrap keys when inspected. The committed Compose document and
the isolated container had neither key.

Redfish, DCGM, Modbus TCP and SNMP UDP passed two loopback rounds with external
networking and push disabled. This supports a forbidden database duty for the tested
paths. It does not establish that no database connection was attempted. The live push
path, deployed configuration and actual database identities remain separate review
gates. The earlier D18 baseline and delivery finding stand. Status remains PROPOSED.
F-01 remains open and activation remains blocked.

## Related evidence

- [Service duty design](../COMPOSE-SERVICE-DUTY-DESIGN.md)
- [Offline D01-D18 report](../regression/F-01/COMPOSE-SERVICE-DUTY-ACCEPTANCE-REPORT.md)
- [Resource acceptance matrix](../regression/F-01/COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md)
