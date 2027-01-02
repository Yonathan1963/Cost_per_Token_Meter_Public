# Bootstrap decision test plan

4C.15H.9N-R1 · PROPOSED · F-01 OPEN · Offline planning only

Use the [decision contract](../../BOOTSTRAP-DECISION-CONTRACT.md) with the
[acceptance matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md) and [historical baseline](BOOTSTRAP-BASELINE-REPORT.md).
Every row below is a proposed test family. All 62 acceptance subcases remain NOT RUN.

## Fixtures and oracle

F is an authenticated provisioner with independently attested new storage, matching
typed bindings, current ledger, exclusive control, approved policy, valid unused proof
and confirmed non-revocation. Use ordered synthetic instants before start, at start,
inside, at end and after end. Do not assign production durations.

I is a compatible, healthy, verified initialized installation with a current writer and
no provisioning credentials. A is I with approved adoption history. D is an API
deployment whose resolved configuration excludes bootstrap bindings. Mutate only
the stated fields. Use synthetic values and fake adapters that fail on any write,
network access, initialization or repair call. Capture decisions and sanitized events.

## 9K.10 · Proposed test families

| ID | Matrix | Stimulus | Expected result | Status |
|---|---|---|---|---|
| K01 | AB01c | F at start and inside interval | P9 only, no marker or account write | NOT RUN |
| K02 | AB01c | F without approval or with missing policy limits | P5 for absent proof, P4 for missing profile | NOT RUN |
| K03 | AB05b | F with wrong caller duty, then valid duty but mismatched executor | P1 then P5 | NOT RUN |
| K04 | AB05b | Vary cluster, database, schema, volume, installation, purpose, revision and request IDs separately | P5 for each mismatch | NOT RUN |
| K05 | AB05d | Before start, exactly at end, after end, reversed or empty interval, uncertain clock | P7 for each | NOT RUN |
| K06 | AB05d | Revoked, stale or unavailable revocation check, then revoked and expired | P6 throughout | NOT RUN |
| K07 | AB05e | Unknown issuer, transferred proof on another fresh target, then known clone | P5, P5, P2 | NOT RUN |
| K08 | AB05e | Empty store without attestation, missing exclusive control, then verified prior initialization | P4, P4, P3 | NOT RUN |
| K09 | AB04a | I and A without a bootstrap token, then expired unrelated provisioning approval | S5 throughout, zero proof lookups | NOT RUN |
| K10 | AB04b | Missing marker, UNKNOWN, PENDING, future schema, failed query | S4, S4, S4, S2, S1 | NOT RUN |
| K11 | AB04b | I with stale revision, unresolved primary, then incompatible and stale | S3, S3, S2 | NOT RUN |
| K12 | AB04b | Query failure carrying a synthetic sentinel plus incompatible version | S1, bounded 503 projection with no sentinel, unchanged liveness | NOT RUN |
| K13 | AB06a | Two API starts with I, reverse order, then repeat with PENDING | S5 twice then S4 twice, zero provisioning calls in each order | NOT RUN |
| K14 | AB05a | D with absent, empty, present or unresolved bootstrap binding | Allow only verified absence | NOT RUN |
| K15 | AB04c | I with confirmed total lockout | Proposed S5 and separate alert, pending policy approval | NOT RUN |
| K16 | AB07e | F with used approval, then expired replay | P8 then P7, no automatic retry or status access | NOT RUN |
| K17 | AB01d | F with uncertain prior commit, then inconsistent history plus expired proof | P8 then P2, no consumption | NOT RUN |
| K18 | AB04b | I with failed independent health check, then malformed projection | S6 then S1, no exception details | NOT RUN |
| K19 | AB05b | Duplicate envelope fields, boolean revision, invalid caller combined with stale evidence | P1 for invalid envelope types or caller | NOT RUN |
| K20 | AB05d | F with uncertain consumption and expired proof, then valid proof but uncertain consumption | P7 then P8, deny mutation in both | NOT RUN |

## 9M.12 · Additional controls

Keep K01–K20 unchanged. In K02 remove approval evidence while retaining a valid
request, then restore it and remove the policy limits. In K07 the known clone
is unreconciled. Each variant starts from the named clean fixture unless a
sequence is specified. Mutation denials imply zero writes. S1–S4 and S6 imply
the bounded failure response. All proposed cases remain NOT RUN.

| ID | Matrix | Stimulus | Expected result | Status |
|---|---|---|---|---|
| K21 | AB05b | F with malformed caller and clone, then well-formed F lacking storage attestation, then lacking only approval | P1, P4, P5 | NOT RUN |
| K22 | AB05b | F with two possible primaries and a lock, then one authoritative writer without a verified lock | P2, P4 | NOT RUN |
| K23 | AB05d | F revoked, expired and used, then add a mismatched purpose, then restore binding and clear revocation | P6, P5, P7 | NOT RUN |
| K24 | AB07f | F with unknown consumption, then with authoritative existing marker, then no marker and altered operation inputs | P8, P3, P5 | NOT RUN |
| K25 | AB07e | Expired replay without marker, lookup with absent or wrong-scope read authority, then authorized lookup after revision advance | P7 for mutation, deny both lookups without existence leak, then bounded outcome and both revisions only | NOT RUN |
| K26 | AB01d | F qualifies, reconnect and remove ledger, separately revoke just before reservation | P9 initially, then P2 or P6 respectively, no reservation | NOT RUN |
| K27 | AB04b | Projection unavailable plus unsupported version, unsupported plus stale, stale plus pending | S1, S2, S3 | NOT RUN |
| K28 | AB04b | Missing field, unrecognized enum, explicit UNKNOWN, verified absent marker, absent marker conflicting with history | S1, S1, S4, S4, S3 | NOT RUN |
| K29 | AB04c | Locked I, simulate separate monitor success and failure | Proposed S5 both times, alert or escalation outside API, zero account reads by API | NOT RUN |
| K30 | AB04b | Inject exception and caller ID sentinels twice, vary S1 through S6, toggle process health separately | Exact L08 bodies and status, distinct valid failure IDs matching events, no sentinel, liveness follows process only | NOT RUN |
| K31 | AB05a | D with inherited empty key, masked inherited key, unresolved source, then verified absence | Deny first three, clear binding gate only for last | NOT RUN |
| K32 | AB06a | Two replicas with I, one projection failure, swap failing replica | Healthy S5 and failing S1 independently, liveness unchanged, zero mutations | NOT RUN |
| K33 | AB08e | Promote stale replica without acknowledged receipt, then unknown replication lag | P2 and S3 for both, no retry or inferred freshness | NOT RUN |
| K34 | AB08f | Old writer unfenced after switch, then projection also fails | P2 for both mutation decisions, S3 then S1 for serving | NOT RUN |
| K35 | AB08g | Restored clone with existing PENDING marker and copied approval | P2 before P3, S3 before S4, no transfer or initialization | NOT RUN |
| K36 | AB08d | F qualifies, then writer generation changes before reservation with uncertain commit history | Discard P9, P2 while unresolved, require independent reconciliation | NOT RUN |

## 9M.13 · Review traceability

| Finding | Controls | Added families |
|---|---|---|
| L01 | P1, P4, P5 | K21 |
| L02 | P2, P4 | K22 |
| L03 | P5, P6, P7 | K23 |
| L04 | P3, P5, P7, P8, status authority | K24, K25 |
| L05 | P9 revalidation | K26, K36 |
| L06 | S1–S4 | K27, K28 |
| L07 | Proposed alert policy | K29 |
| L08 | Response, deployment and replica isolation | K30, K31, K32 |
| L09 | Writer history and restore | K33, K34, K35, K36 |

## 9K.11–12 · Review and handoff

The primary H.9 set is AB01c, AB04a, AB04b, AB05b, AB05d, AB05e and AB06a.
Other references exercise dependencies only. Repeat forward and reverse, compare
normalized outcomes and event classes, and rerun clean controls after faults.
Require zero side effects and bounded output for every decision. Check that the
correlation ID joins the internal event without retaining the injected sentinel.
A disagreement stops the review. Record fixture ID, input variant, expected and
observed code, side-effect counters and revision without sensitive input values.

Offline results cannot prove database serialization, effective privileges, HTTP
behavior or writer fencing. Keep these checks for integration and H.15 acceptance.
Document checks alone do not change any matrix status.

## 9N-R1 · Additional offline controls

Retain K01–K36. K01 and K02 cover provisioning prerequisites adjacent to AB01c.
K46 and K47 target initialization denial on an existing marker. Use independent
synthetic snapshots, a read-authority stub and side-effect counters. The proposed
oracles below describe decisions only. Positive results never perform writes.

| ID | Matrix | Stimulus | Expected result | Status |
|---|---|---|---|---|
| K37 | AB05b | F without request ID, then retry with a new request ID but the same consumed operation and no marker | P1 then P8, no new operation | NOT RUN |
| K38 | AB05b | F with each required fact removed or unknown in turn, including an unclassified prerequisite, then clean F | Earliest applicable P1–P8, residual unknown P4, never P9 until clean F | NOT RUN |
| K39 | AB07f | Coherent marker plus changed operation inputs, then unchanged inputs with a valid scoped read grant | P3 for both mutations, changed lookup denied, exact lookup returns bounded historical and current revisions | NOT RUN |
| K40 | AB07e | Query existing and absent operations without authority and with wrong-scope authority, then valid read grant after execution expiry | Identical external denials for unauthorized variants, authorized bounded lookup only, zero writes | NOT RUN |
| K41 | AB07g | Known abort with no consumption, retry allowed after revalidation, then independently exhaust budget or revoke | Eligible for bounded retry only in first variant, no automatic execution, stop on exhaustion or revocation | NOT RUN |
| K42 | AB07c | Lost reply without conclusive rollback, then evidence of acknowledged creation with missing marker | P8 for coherent unresolved operation, P2 for contradictory history, no mutation | NOT RUN |
| K43 | AB04b | ABSENT with supported outer versions and no lifecycle version, missing tag, PRESENT without lifecycle version, failed query | S4, S1, S1, S1 respectively | NOT RUN |
| K44 | AB04b | ABSENT with prior initialization, UNKNOWN with coherent history, PRESENT with unsupported version and stale history | S3, S4, S2 respectively | NOT RUN |
| K45 | AB04b | Separate K30 fixtures for failed query with sentinel, healthy I, I with failed or unknown process health and I with failed dependency | S1/503, S5/200, S5/503, S6/503 respectively for responsive adapter. Liveness follows process alone. Check exact L08 bodies and failure events | NOT RUN |
| K46 | AB01c | Coherent PENDING with missing initialization approval, then only valid provisioning approval | Deny both initializations, unchanged marker and revision, S4, zero operator writes, consumption and success events | NOT RUN |
| K47 | AB01c | Same pending fixture with initialization grant at exclusive expiry, after expiry or for another revision | Deny all, preserve PENDING and revision, S4, no creation, consumption or success event | NOT RUN |
| K48 | AB08f | New primary reachable while old writer fence failed, then fence status unknown | P2 and S3 for both, block both writers, no fallback | NOT RUN |
| K49 | AB08d | Reconcile acknowledged initialized scope after promotion. Repeat with each required confirmation absent | Full fresh evidence permits S5 with healthy dependencies and P3 for fresh mutation. Ambiguous continuity gives P2 and S3, no duplicate write | NOT RUN |

For K38 classify missing envelope fields as P1, missing ledger as P2, missing
attestation or policy as P4, absent approval as P5, unknown revocation as P6,
uncertain clock as P7 and unknown consumption as P8. Existing marker is a P3
control. For K45 repeat each failure twice with independent correlation IDs.
For K49 hold projection format and versions valid while varying continuity.
Do not score these examples as deployed acceptance or policy ratification.
