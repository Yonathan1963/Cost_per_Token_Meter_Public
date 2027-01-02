# Bootstrap decision contract

4C.15H.9N-R1 · PROPOSED · F-01 OPEN · No execution authority

At `ad92f5e00d96bc4ce27573952ec146ca2a4ff851`, the [baseline](regression/F-01/BOOTSTRAP-BASELINE-REPORT.md)
records an OK readiness field after a failed commit. The new decision must distinguish
service availability from permission to provision storage. Neither answer implies the other.

This draft applies [ADR-003-F](decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md)
and the [lifecycle design](BOOTSTRAP-LIFECYCLE-DESIGN.md). The [offline plan](regression/F-01/BOOTSTRAP-DECISION-TEST-PLAN.md)
maps examples to the [acceptance matrix](regression/F-01/BOOTSTRAP-ACCEPTANCE-MATRIX.md).
All 62 acceptance subcases remain NOT RUN.

## 9K.2–4 · Independent inputs

Use separate pure decisions for provisioning, deployment and serving. No decision opens
a connection, consumes an approval, repairs an account or changes a marker. Ordinary API
startup must work without receiving any provisioning credential.

| Source | Required evidence | Trust boundary |
|---|---|---|
| Installation authority | Issuer, approval ID, operation ID, purpose, executor, start and end | A trusted verifier binds one approved request to the external storage creation record. Caller claims alone carry no authority. |
| Independent inventory | Cluster, database, managed schema, volume identity, installation ID, expected revision | Compare every binding with both request and observed target. A matching hostname or empty database is insufficient. |
| Execution adapter | Authenticated login, effective role, exclusive writer evidence, migration ledger and scope history | Recheck against the current target. Reject owner substitution, mixed snapshots and stale observations. |
| Policy provider | Approved issuer and executor set, trusted time, current revocation status, validity and retry limits | Require an applicable reviewed profile. No implicit limits or grace period. |
| Readiness adapter | Bounded read-only projection of compatibility, lifecycle state, revision and writer continuity | Keep account data, proof material and operation history outside the API projection. Route lockout alerts separately. |

Reject missing, duplicate, malformed, ambiguous or unrecognized required facts. Use exact
typed identifiers from the approved profile. Never coerce nulls, booleans or strings to
revision numbers. Only comparable trusted instants in a nonempty interval qualify.
Require start <= now < end. If clock uncertainty overlaps either excluded region, deny.
A retry never extends validity. Require current affirmative evidence of non-revocation.

## 9K.5–6 · Provisioning precedence

Evaluate the first applicable row. Codes are internal and proposed. Missing evidence
for a later stage cannot be interpreted as positive evidence. Ineligible requests never
reach a mutating interface. For a known non-fresh target no approval lookup is necessary.

| Rank | Condition | Result |
|---|---|---|
| P1 | Malformed request envelope, unauthenticated executor or wrong duty | DENY_CALLER |
| P2 | Uncertain writer continuity, contradictory history, unresolved restore or clone, missing or incompatible migration ledger | HOLD_SCOPE |
| P3 | Existing marker, adopted or legacy storage, prior initialization or lockout | NO_FRESH_PATH |
| P4 | Missing fresh storage attestation, unproven provisioning exclusivity or incomplete reviewed profile | DENY_EVIDENCE |
| P5 | Absent approval, failed origin verification, untrusted issuer or mismatched binding including changed operation inputs | DENY_BINDING |
| P6 | Revoked, unknown or stale revocation status | DENY_REVOCATION |
| P7 | Invalid interval, untrusted clock, outside validity or profile limits exceeded | DENY_TIME |
| P8 | Used or unknown consumption of approval or operation, uncertain prior commit or unresolved replay | STATUS_ONLY |
| P9 | All checks affirmative, including authoritative unused status | CHECK_RESERVATION |

### 9M.3–7 · Classifying overlapping evidence

**L01.** P1 checks request shape before evaluating evidence. Missing required request
fields, duplicate keys, unknown types and boolean revisions are malformed. An adapter
represents unavailable external evidence as a typed absence. With all other facts valid,
missing independent storage evidence or policy gives P4 and missing approval gives P5.
In K02, absent proof means absent approval. An absent approval is distinct from a
request that omits its required approval ID.

**L02.** P2 asks whether this is the authoritative writer with coherent history.
P4 asks whether this specific provisioner has exclusive control for the operation.
A healthy primary with no verified provisioning lock fails P4. Conflicting primary
evidence takes P2 even if a lock exists. A coherent existing marker takes P3 before
checking fresh authority. Verified adoption always preserves the existing lifecycle.

**L03.** P5 checks authenticity and binding only. Compare the authenticated issuer,
executor, purpose, scope tuple, expected revision, approval ID and operation ID to
their independent sources. A wrong duty is P1. A permitted executor differing from
the approved one is P5. With valid bindings, revoked or indeterminate revocation
takes P6 even after expiry. P7 includes empty intervals and uncertain time. Missing
profile limits take P4, exceeding defined limits takes P7.

**L04.** Evaluate a mutation separately from an outcome lookup. P3 wins over P8
when an authoritative marker exists. Without one, a known operation with altered
inputs fails P5 before any replay result. An unchanged operation with uncertain
consumption takes P8 if no earlier denial applies. Expiry takes P7 before P8.
For lookup require independent current read authority bound to both operation and
scope, and reject changed requests. Return only bounded outcome and historical
and current revisions. Deny unauthorized lookup without revealing existence.
Never replay a mutation on an uncertain outcome. Resolve receipt, event and revision
against the authoritative writer and independent deployment record. Only confirmed
non-commit permits a bounded retry under current approval.

**L05.** P9 is advisory. H.10 must discard a cached decision on reconnect or primary
generation change, reacquire exclusive control and repeat P1 through P9 under the
current fence immediately before reservation. Require matching migration ledger,
fresh inventory, current policy, clock, revocation and unused evidence. A failed
recheck stops the write. Client checks cannot replace a deployment-enforced fence.

STATUS_ONLY grants no read capability. A separately authorized reader may reconcile an
outcome even when expired credentials prevent mutation. Reject changed inputs for the
same operation. Unknown consumption never passes P9. Keep historical and current revisions distinct.

R03 permits a first marker only for attested new storage with no prior marker. H.10
must revalidate under exclusive control and atomically reserve scope, consume approval,
record operation and event, and create PENDING revision 1. On failure roll back all.
A losing writer cannot overwrite the winner. P9 alone cannot initialize. H.12 needs
a distinct grant for the matching pending revision. Verified legacy adoption records
INITIALIZED directly and preserves accounts. Reconcile restored state independently.

## 9K.7–8 · Deployment and serving

Reject deployment if an API bootstrap binding is present, even when empty, or its
absence cannot be established. Keep this gate independent of the readiness probe.
Liveness measures process health only. The read-only readiness decision uses the
first applicable row below. A missing provisioning proof never invalidates an otherwise
healthy initialized installation.

| Rank | Condition | Internal result |
|---|---|---|
| S1 | Projection failed, unavailable or structurally invalid | STATUS_UNAVAILABLE |
| S2 | Unsupported schema or lifecycle version | INCOMPATIBLE |
| S3 | Unresolved writer, contradictory history, inconsistent revision, stale status or unreconciled restore | RECONCILE |
| S4 | Confirmed absence of a marker, explicit UNKNOWN or PENDING in a coherent projection | NOT_INITIALIZED |
| S5 | Verified INITIALIZED including approved adoption, all non-process serving checks satisfied | READY |
| S6 | Any remaining combination | UNREADY |

### 9M.8–11 · Projection, alerts and deployment

**L06.** S1 covers a failed query, invalid type, absent required field or unknown
enum value. An explicit UNKNOWN enum is valid. S2 requires a readable version
outside the approved range. S3 covers well-formed but conflicting observations,
including a missing marker contradicted by a recorded initialization. Only an
authoritative observation of absence without conflict can take S4. An otherwise
valid initialized scope with a failed independent health check takes S6.

**L07.** Proposed policy pending ratification: confirmed administrative lockout
alone leaves S5 eligible if every other check succeeds. A separately authorized
monitor raises an administrative alert. The API receives neither account details
nor a grant to inspect or change principals. A failed alert channel requires
operational escalation. It cannot authorize repair. Keep rollout blocked until
the policy and alert authority are approved. R01 still requires separate
reactivation approval.

**L08.** Proposed JSON response allowlist, subject to client compatibility review:

| Decision | HTTP | Exact body fields |
|---|---|---|
| S5 and healthy process | 200 | `{"status":"ready"}` |
| S1–S4, S6 or process health not verified | 503 | `{"status":"unavailable","correlation_id":"<id>"}` |

For each failure generate a fresh opaque server ID, proposed as 32 lowercase hex
characters. Ignore incoming IDs for this purpose. Emit only this ID and the
bounded internal reason in the diagnostic event. No extra response keys, raw
exceptions, SQL, connection strings, proof values or principal fields. Line 114
is a static review lead. No actual HTTP disclosure was established.
Keep a healthy process live across all readiness failures. A failed process
health control remains failed even when the lifecycle snapshot qualifies for S5.
For deployment evaluate the full resolved binding graph, including inherited
and indirect sources. Deny present, empty, inherited or unresolved bootstrap
bindings even if local overrides mask their provenance. Verified absence clears
only this gate. No serving path consumes bootstrap material.

**L09.** Missing acknowledged history after promotion, an unfenced former primary,
unknown replication lag or a restored PENDING clone with copied authority require
P2 and S3 when the projection is readable and compatible. If unreadable return S1
independently. Quarantine mutations until the independent record, authoritative
receipt, revision, durability evidence and writer generation agree and the old
writer is fenced. Require a reviewed new binding for a clone. Never transfer its
approval or infer freshness from the loss of local records.

## 9K.9 · Integration boundaries and open decisions

| Package | Evidence required before integration |
|---|---|
| H.10 | Durable marker, adoption inventory, first-marker uniqueness and ledger checks |
| H.11 | Effective grants per path, separate status owner and isolation of owner-equivalent migration under R02 |
| H.12 | Atomic initialization, concurrent loser behavior, replay reconciliation and bounded retry |
| H.13 | Writer fencing, restore history, approved recovery and separate receipt verifier under R01 |
| H.14 | Remove automatic bootstrap from serving and routine jobs, enforce prerequisite order and test rollback |
| H.15 | Independent acceptance with deployed identities and actual transport observations |

Open decisions include issuer trust, clock and uncertainty source, revocation freshness,
profile limits, exclusive control evidence, lockout policy and external response compatibility.
No production values are set here. Missing prerequisites block the relevant operation.

## 9N-R1 · Decision boundaries

### L01 and P9 · Required facts

The request ID is a mandatory envelope field (P1). It identifies the attempt.
The operation ID identifies the intended change across attempts. Compare the
immutable operation inputs separately from the request ID. Changing only the
attempt ID cannot turn a replay into a new operation.

P9 requires an explicit positive result for every applicable check, including
confirmed absence of a prior marker, affirmative unused status for both IDs
(approval and operation), and a current fence. Apply P1 through P8 in order.
If no denial matches but a required fact remains unclassified, return P4
(DENY_EVIDENCE) as the final fallback before P9. Preserve specific results
such as P6 for unknown revocation and P8 for unknown consumption. Never derive
approval by negating a list of failures.

### L04 · Fresh mutation, lookup and retry

Use independent decisions for a fresh mutation and a status request. For K24
and K25, distinguish a coherent marker from operation history. A used or
unresolved operation alone does not establish a marker. A missing marker
contradicting acknowledged creation is P2. The following rows assume a valid
caller, coherent evidence and no earlier denial.

| Observation | Fresh mutation | Separate lookup |
|---|---|---|
| Marker present, same operation with changed inputs | P3, no write | Reject changed inputs even with a read grant |
| Marker present, exact completed operation | P3, no write | With matching read authority return bounded outcome and revisions |
| No marker, known request changed | P5, no write | Reject changed inputs |
| No marker, uncertain commit with coherent writer | P8, suspend mutation | Authorized reader may obtain bounded unresolved status |
| No marker, expired execution grant | P7, no write | Assess read authority independently |

Check read authority for the scope and operation before disclosing existence.
Use the same external denial for unauthorized, mismatched and unavailable-to-caller
records. No credential, account field or mutation is returned. An absent receipt
alone never proves rollback. Require authoritative confirmation of non-commit,
no surviving consumption or success event, reconciled history, current fencing,
current approval and remaining retry budget. Repeat every applicable decision
under lock. An unresolved prior operation cannot bypass P8. A used approval
cannot be reused. A confirmed abort may be retried under the same logical
operation only if the authoritative record explicitly permits retry and shows
no consumption. If the budget or deadline is exhausted, stop.

### L06 · Tagged status snapshots

Every readable snapshot carries a projection version, schema version, writer
generation and history assessment. Use an explicit marker tag. The lifecycle
version and revision belong to a present marker, independent of the two outer
versions. Reject unexpected fields, wrong types and missing required outer
fields at S1. Apply S2 for readable unsupported versions before S3.

| Tag | Marker fields | Result with supported outer versions |
|---|---|---|
| ABSENT | Explicit authoritative absence, no marker payload | S4 before first marker, S3 if external history contradicts absence |
| PRESENT | Lifecycle version, revision and recognized state required | Missing required field S1, unsupported version S2, inconsistent history S3, otherwise apply S4–S6 |
| UNKNOWN | Explicit inability to establish marker state, no marker payload | S4 when history is coherent, S3 if writer or history is disputed |
| Missing or unrecognized tag | Any | S1 |

A failed query cannot produce ABSENT. Neither ABSENT nor UNKNOWN authorizes
provisioning. Only independently attested fresh storage can enter the P path
to reservation. Reconciled legacy storage follows adoption instead.

### L08 · Process health and final serving decision

Compute lifecycle eligibility without consulting process liveness. S5 requires
all non-process serving prerequisites. S6 includes an independent dependency
failure. Liveness is positive only for a healthy process. Final readiness
requires both S5 and positive liveness. For a responsive probe adapter use
the L08 success body only for this conjunction. Otherwise use the L08 failure
body. Record PROCESS_UNHEALTHY internally for S5 with failed or unknown process
health. For other lifecycle failures retain the lifecycle reason. An unreachable
process cannot return a body and must never be treated as ready.

### AB01c · Existing PENDING installation

An initializer needs separate current authorization bound to the exact pending
scope and revision. A provisioning approval cannot substitute. Missing, expired
or mismatched initialization authority denies initialization. Preserve the marker
and revision, create no operator, consume no approval, emit no success event and
leave readiness at S4 for an otherwise coherent PENDING snapshot. A fresh
provisioning attempt sees P3. H.12 must test the actual transaction independently.

### L09 · Reconciliation and policy gates

A failed fence keeps both writers blocked even if the new primary responds.
Before restoring eligibility require evidence that the old writer is fenced,
the new generation is authoritative, durability requirements hold and receipt,
event, revision and independent history agree. Discard old snapshots and re-evaluate.
A verified existing INITIALIZED scope may then reach S5 and remains P3 for fresh
provisioning. No promotion or reconciliation authorizes a repeated mutation.
Lockout policy, alert authority, external response compatibility and deployment
limits remain pending separate review. This draft grants no activation.
