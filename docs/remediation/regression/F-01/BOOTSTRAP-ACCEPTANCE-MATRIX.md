# Bootstrap acceptance matrix

**Status** PROPOSED. AB01-AB12 NOT RUN. F-01 open. No activation.
Baseline `c1a92ef79ecd333be781c7d1952f4de092c3e2df`.
[Decision](../../decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md)
and [design](../../BOOTSTRAP-LIFECYCLE-DESIGN.md).

## 6K - Execution contract

Future execution requires a separately approved disposable lab, synthetic
credentials, pinned source and image, known target and verified roles.
Reset to a known fixture per subcase. Record scope, revision, effective
session and current identities, event IDs, row counts, readiness, exit
status and redacted reason. Compare credentials inside the harness and
export only equality flags. Never export tokens, digests or raw exceptions.
Observe committed state from an independent connection. Repeat each case,
including reversed ordering where relevant. A parent passes only when
every listed subcase and negative control meets its expected outcome.
Missing evidence remains open. Static review is not an execution result.

| ID | Fixture and required subcases | Expected observations | Status |
|---|---|---|---|
| AB01 | a. Attested fresh PENDING, authorized init. b. Repeat same request. c. Absent or expired approval on fresh target. | a. Exactly one operator, state transition and success event in one commit. b. No additional write. c. Denied, still pending and unready. | NOT RUN |
| AB02 | a. Existing active operator. b. Active plus disabled. c. Replay operation ID with changed inputs. | a/b. Startup preserves IDs, flags, credentials and revision. c. Reject inconsistent replay without rotation. | NOT RUN |
| AB03 | a. Disabled original ID. b. Disabled other ID only. c. No remaining accounts after prior init. Repeat with same and changed token. | No automatic creation, reactivation or credential update. Preserve history, signal lockout and reject stray bindings. | NOT RUN |
| AB04 | a. Initialized API with no bootstrap token. b. Missing marker, pending state, future version or failed status query. c. Initialized but locked out. | a. Ready with valid schema. b. Unready with bounded reason. c. Raise admin alert and retain ordinary service readiness if otherwise healthy. Zero init calls throughout. | NOT RUN |
| AB05 | a. Stray API secret. b. Wrong scope, revision or login. c. Empty legacy database without marker. | Reject deployment or operation as appropriate. No attempt to convert unknown state to fresh. No secret output. | NOT RUN |
| AB06 | a. Two API replicas. b. Barrier-synchronized initializers with same operation. c. Distinct operations and IDs. d. Concurrent admin mutation. | Zero API provisioning calls. Only one authorized first creation and event. Other attempts replay safely, serialize or fail. No partial state or unbounded wait. | NOT RUN |
| AB07 | a. Inject failure after insert, audit or state write before commit. b. ID or digest collision. c. Lost commit reply. d. Timeout and retry. | a/b. Rollback with no success event. c. Reconcile before retry. d. Bounded failure then authorized retry. Exactly one committed outcome after valid completion. | NOT RUN |
| AB08 | a. Repeated migration. b. Approved legacy adoption. c. Ambiguous history, stale restore or incompatible rollback. | a. No principal changes. b. One adoption event, preserve disabled flags and credentials. c. Block until reconciliation. No implicit initializer. | NOT RUN |
| AB09 | a. Repeat catalog seed. b. Repeat demo seed with existing disabled accounts. c. Inject seed failure. | Preserve operator identities, credentials and initialization history. No automatic repair. Failed prerequisite job blocks dependent startup. | NOT RUN |
| AB10 | a. Explicit isolated demo install. b. Demo off. c. Upgrade with rotated secret. Run Compose and Helm variants, including wait mode. | a. Approved demo login succeeds after prerequisites. b. No demo credentials. c. No reset. Check job order, no readiness deadlock and no bootstrap secret in serving manifests. | NOT RUN |
| AB11 | a. Authorized recovery during total lockout. b. Missing approval, expired, wrong target or replay. c. Failed repair. | a. Only approved account changes, prior credential denied, original init evidence retained. b/c. No unauthorized changes. Correlate success, denial and failure audits. | NOT RUN |
| AB12 | a. Restricted API login and ordinary requests. b. Attempt init, direct writes and role escalation from serving duties. c. Verify separately authorized admin operations. | a. Normal operation without bootstrap grants. b. Denied on every enabled path, simulator has no DB binding. c. Explicit policy enforced. Record identity per replica and path. | NOT RUN |

## Evidence review

Retain a redacted fixture manifest and before/after checks for each case.
Review upgrade and failure paths in both deployment modes. Report cache
freshness separately under ADR-003-B. Do not infer production readiness,
CI coverage or release authorization from this matrix.

## 6O - Additional mandatory controls

Keep the original 38 named subcases above. The 24 below extend their
respective parents under the same execution and evidence rules. Count
each named subcase once even if it requires multiple permutations.
Every applicable permutation must pass. All 62 remain NOT RUN.

| Subcase | Required stimulus | Observable result | Status |
|---|---|---|---|
| AB01d | Present a fresh scope proof and force failure before the marker commit. | No marker, consumed approval or success event survives. A valid retry produces one PENDING revision 1. | NOT RUN |
| AB01e | Race two provisioners for one attested scope. | One pending marker and receipt. The loser cannot overwrite either or initialize with the provisioning grant. | NOT RUN |
| AB03d | Request a replacement operator during lockout using a rotation grant. | Reject replacement and preserve all disabled flags and account IDs. | NOT RUN |
| AB04d | Lose authoritative status during a primary switch. | Readiness withheld until state and writer reconcile. No API bootstrap call. | NOT RUN |
| AB05d | Use proof before its start, at expiry, after revocation or with uncertain time. | No marker or consumption on any attempt. Log bounded denials. | NOT RUN |
| AB05e | Transfer an approval to a clone or change issuer, executor or storage identity. | Reject mismatches even with an empty store. No implicit adoption. | NOT RUN |
| AB06e | Race recovery with disablement of the same target. | Serialize, recheck revision and reject stale repair. No implicit reactivation. | NOT RUN |
| AB06f | Start a legacy writer during cutover with mixed versions. | Fence it before the new writer starts. Failed fencing stops the rollout. | NOT RUN |
| AB07e | Lose the commit reply and let execution authority expire before replay. | Reject expired replay. A separately authorized reader sees bounded status only. | NOT RUN |
| AB07f | Advance revision after a committed operation, then repeat lookup and mutation. | Report historical and current revisions separately to an authorized reader. Reject stale writes. | NOT RUN |
| AB07g | Lose connection before commit and force a known abort. | Confirm non-commit and current authority before bounded retry. One eventual success event. | NOT RUN |
| AB07h | Fail the durable local audit append or exhaust the retry deadline. | Rollback incomplete work, withhold success and stop retries at the limit. | NOT RUN |
| AB08d | Trigger failover during commit with unknown outcome. | No new mutation until authoritative receipt, event and independent record agree. No duplicate creation. | NOT RUN |
| AB08e | Force promotion of a replica missing an acknowledged event. | Quarantine scope, withhold readiness and deny replay even if a local marker is missing. | NOT RUN |
| AB08f | Keep the old primary reachable or simulate conflicting writer evidence. | Both mutation paths remain blocked until exclusive writer authority is demonstrated. | NOT RUN |
| AB08g | Restore a clone with copied PENDING state or a stale revision. | Reject old proof, require independent reconciliation and a reviewed binding. | NOT RUN |
| AB08h | Roll back to an older build after initialization. | Preserve marker and history. Block fallback to an unfenced bootstrap path. | NOT RUN |
| AB10d | Run Helm install and upgrade with and without waiting. Delay prerequisites. | Serving release follows completed prerequisites. No circular dependency or premature readiness. | NOT RUN |
| AB10e | Remove a required secret or exceed a job deadline in Compose and Helm. | No dependent launch, no secret output. Resume only from a verified gate with current approval. | NOT RUN |
| AB11d | Request activation of a disabled target without separate reactivation approval. | Deny, retain disabled state and correlate the denial with the request. | NOT RUN |
| AB11e | Interrupt secure delivery after repair commit. | Old credential revoked, new credential gated, no replay of secret. Require approved replacement if custody is unknown. | NOT RUN |
| AB11f | Drop the external audit acknowledgement and retry delivery. | One durable event ID, bounded redelivery and deadline alert. No repeat repair. | NOT RUN |
| AB11g | Acknowledge delivery for an obsolete revision, then for the approved one. | Stale acknowledgement cannot release credentials. Valid receipt cannot clear disabled status. | NOT RUN |
| AB12d | Check direct, inherited, PUBLIC and settable rights across all lifecycle callers and owners. | Only the specified operation is reachable. No owner assumption, shared executor or new legacy grants. | NOT RUN |

## Review traceability

| Finding | Design rule | Required subcases |
|---|---|---|
| 6N.4 | Authority boundaries and ownership | AB12a, AB12b, AB12c, AB12d |
| 6N.5 | First marker transition | AB01d, AB01e |
| 6N.6 | Issuer and validity | AB05d, AB05e |
| 6N.7 | Status versus mutation | AB07e, AB07f, AB07g, AB07h |
| 6N.8 | HA, restore and compatibility | AB04d, AB06f, AB08d, AB08e, AB08f, AB08g, AB08h |
| 6N.9 | Recovery, delivery and revocation | AB03d, AB06e, AB11d, AB11e, AB11f, AB11g |
| 6N.10 | Prerequisite ordering and deadlines | AB10d, AB10e |
| 6N.13 | Negative coverage across all extensions | AB01e, AB05d, AB07e, AB08e, AB11d, AB12d |

## 6P-R1 - Interpretation of existing acceptance requirements

These checks apply within the named subcases. The original expectations
remain mandatory. No cases are added. All 62 remain NOT RUN.

| Review | Existing subcases | Additional observations required for acceptance |
|---|---|---|
| R01 | AB11d, AB11e, AB11g, AB12d | Confirm the verifier has only receipt authority. Before receipt and after interruption the gate stays closed. Reject expired, wrong-target, wrong-revision and replayed proofs without mutation. A valid receipt releases only its own gate once with an atomic audit event. Verify rollback on audit failure, no secret output and no change of disabled status or roles. |
| R02 | AB08a, AB08b, AB08h, AB12d | Separate serving-role denials from the dedicated migration window. Record owner-equivalent scope, effective identity, approved actions, absence of bootstrap inputs and lifecycle calls, session isolation and expiration of access on success, failure and timeout. Verify no owner assumption by serving identities. Require separate authority for adoption. |
| R03 | AB01d, AB01e, AB05c, AB05d, AB05e, AB08b | Observe the unique revision-1 PENDING marker only with fresh evidence and an unused provisioning approval. Check no marker on rollback, separate authority for initialization, no write on ambiguous history and direct adoption to INITIALIZED without account changes. Reject reset after lockout, restore or recovery. |

For AB12d the prohibition on owner assumption applies to normal job and
serving identities and to lifecycle callers. Assess the dedicated migrator
under R02 during its authorized window. Any unapproved escalation or
continued access after that window fails the case.
