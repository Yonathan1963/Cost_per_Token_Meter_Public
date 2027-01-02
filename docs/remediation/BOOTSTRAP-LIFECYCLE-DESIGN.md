# Bootstrap lifecycle design

**Status** PROPOSED. F-01 open. No activation.
Baseline `c1a92ef79ecd333be781c7d1952f4de092c3e2df`. See
[ADR-003-F](decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md)
and the [AB matrix](regression/F-01/BOOTSTRAP-ACCEPTANCE-MATRIX.md).

## 6B - Existing contracts and proposed changes

| Source | Constraint retained | Review before implementation |
|---|---|---|
| [Privilege design](DATABASE-PRIVILEGE-DESIGN.md) and [matrix](DATABASE-PRIVILEGE-MATRIX.md) | Separate schema owner, migration and serving duties | Add positive and negative rights for init, adoption, status and recovery |
| [Provisioning](ROLE-PROVISIONING-AND-MIGRATION-DESIGN.md) | Operator-controlled provisioning and separate credentials | Define who attests fresh scope and who approves legacy adoption |
| [Runtime manifest](RUNTIME-LOGIN-MANIFEST-DESIGN.md) | Check effective logins on actual paths | Extend coverage for one-shot jobs, never reuse a serving login |
| [Authentication](PRINCIPAL-AUTHENTICATION-DESIGN.md) | Principal authorization remains separate from service identity | Remove bootstrap access while retaining reviewed admin functions |
| [Compose duties](COMPOSE-SERVICE-DUTY-DESIGN.md) | Inventory every enabled consumer and path | Add initializer explicitly, review seed, CLI and demo separately |
| [Session report](regression/F-01/APPLICATION-DATABASE-SESSION-IDENTITY-ACCEPTANCE-REPORT.md) | Prior lab evidence is scoped to its fixtures | Collect fresh evidence for proposed execution paths |

## 6C - Installation and adoption

Proposed scope is one approved principal store per installation. Bind the
installation ID to the reviewed cluster, database and managed schema.
Confirm this unit for multi-schema deployments. Reject conflicting scope,
unsupported versions and ambiguous provenance.

1. Fresh install requires an external provisioning authorization tied to
   the target, revision and operation ID. The provisioner verifies new
   storage, expected schema and absence of legacy data, then creates the
   singleton PENDING record. Only a reviewed provisioning path may do this.
2. On upgrade, inventory existing IDs, enabled flags, roles, migration
   ledger and audit history under restricted access. A missing row means
   UNKNOWN even for an empty principal table. Do not initialize on upgrade.
3. For verified legacy installations, a separate adoption operation records
   INITIALIZED and an adoption event atomically without changing credentials,
   roles or disabled flags. Record unknown historical creator explicitly.
   Accounts all disabled remain disabled. Ambiguous history requires review.
4. Following a restore or clone, compare the installation identity and last
   revision with an independent deployment record. Quarantine stale backups,
   copied pending markers and mismatches until approved reconciliation.

## 6D - Durable record and transitions

Use a unique key on the managed scope as well as a unique installation ID.
A random ID alone cannot prevent two rows for the same scope. Proposed fields
include state_version, state, revision, installation_id, scope reference,
origin (fresh or adopted), initialized_at, initialized_by, original principal
reference when known, operation ID and audit reference. Keep original
provenance immutable across recovery. Never store tokens, token digests,
connection strings or secret payloads in lifecycle state or audit output.

| Observed state | Permitted action | Result |
|---|---|---|
| UNKNOWN without conclusive provenance or with inconsistent evidence | Review only | Remain UNKNOWN, block writes and readiness |
| UNKNOWN with verified fresh storage and a valid unused provisioning approval | Provision under exclusive control | Atomically create PENDING at revision 1 with receipt and event |
| UNKNOWN with independently verified legacy history and adoption approval | Adopt under review | INITIALIZED with adoption evidence, preserve every account and credential |
| Restore or clone pending reconciliation | Verify provenance and external history | Quarantine until approved reconciliation, never reinterpret as fresh |
| PENDING with a separate initialization grant for this revision | Initialize exactly once | INITIALIZED and revision increment |
| PENDING after confirmed rollback | Revalidate authorization and retry within limits | No partially committed operator |
| INITIALIZED with active operator | Verify status | No account mutation or secret rotation |
| INITIALIZED without active operator | Alert and request separate recovery | Remain initialized, ordinary service policy unchanged |
| Future version or stale revision | Stop transition | No fallback to fresh |

R03. This table governs state transitions together with the authority rules
in 6O. Inconsistency, unsupported versions and stale evidence take priority
over any claimed approval. A lost commit reply triggers reconciliation.
A failed marker transaction leaves no marker. A confirmed rollback of the
later operator transaction preserves PENDING. Once INITIALIZED, disablement
and authorized repair preserve that state. Never transition back to PENDING.

UNKNOWN is a classification of evidence. A missing marker cannot grant
permission to insert PENDING. Recovery is an audited action, never a reset.

## 6E - Transaction and race handling

1. Verify the execution login, target, request authorization and expiry.
   Begin a transaction and lock the unique scope row before reading state.
   Missing row aborts. Serialize provisioning separately through the scope
   uniqueness constraint. Lock order is scope, principal IDs in stable
   order, then audit append. All competing administrative writers must use
   the same protocol or be excluded by privileges and a maintenance fence.
2. Recheck revision, operation ID, authorization, state and absence of
   conflicting accounts under lock. An exact completed retry returns
   ALREADY_INITIALIZED with no new secret. A different request cannot
   reuse the prior operation ID. Reject a changed payload or stale grant.
3. Insert exactly one operator using a reviewed credential path. Require
   positive row evidence. ID conflict, digest conflict or zero affected rows
   abort the transition. Write the audit event and conditional state update
   in that transaction. Require one matching state row and a successful commit.
4. On timeout, deadlock or failure, roll back and close. Limit retries.
   On lost commit acknowledgement, query durable state and event by operation
   ID before retry. Never log success solely because a helper returned.
   Reconcile external audit delivery using an idempotent event reference.

## 6F - Proposed authority boundaries

| Duty | Positive authority | Explicit denial |
|---|---|---|
| Provisioner / adopter | Attest scope or adopt reviewed legacy state | No routine user login or credential replacement |
| Migrator | Reviewed schema changes | No first-operator token or automatic initialization |
| One-shot initializer | Execute only the approved initialization operation for its scope | No arbitrary principal DML, role grants, adoption or recovery |
| Recovery executor | Approved narrow account repair for one request | No lifecycle reset, schema ownership or general role management |
| Runtime API | Read bounded status, authenticate, invoke separately authorized admin operations | No bootstrap secret, direct lifecycle writes or init execution |
| Seed and demo | Catalog and explicitly authorized demo data | No implicit operator creation or existing credential replacement |
| Worker, collector, simulator | Existing reviewed duties | No bootstrap secret or execution. Simulator has no database binding |

Resolve exact role names and grants during privilege review. Verify both
session_user and current_user with OIDs, memberships, SET ROLE reachability,
effective schema rights and pool/raw path evidence. If elevated routines
are needed, review dedicated NOLOGIN owners, fixed trusted search paths,
qualified objects, restricted EXECUTE and removal of PUBLIC access in the
same deployment transaction. Never reuse readiness or authentication owners.
Revoke temporary access and remove secret mounts after completion.

## 6G - Recovery, disablement and audit

Require an authenticated out-of-band request, independent approval, target
and revision binding, expiry and a unique operation ID. Record request,
approvers, actor, target, outcome and timestamps without secret material.
Recheck disabled status under lock. Permit only the approved repair, such
as issuing a replacement credential to an explicitly selected account.
Reactivation requires explicit authorization. Preserve unrelated accounts
and the original initialization event. Reject replay and record denials
outside any rolled-back mutation. Reconcile uncertain outcomes before retry.
Test revocation, secure delivery and recovery access during total lockout.

## 6H - Readiness and errors

Liveness reports process health. Readiness requires the existing schema
version check plus a separate approved, read-only status check returning
only a bounded result. Pending, missing, incompatible or unreadable state
keeps readiness false. No API replica initializes or repairs accounts.
A stray bootstrap binding fails deployment validation. A valid initialized
store with all operators disabled triggers an administrative alert without
automatically taking down unrelated authorized traffic. Ratify this policy.
Fail closed on authorization uncertainty. Emit a redacted reason and
correlation ID. Never expose raw database exceptions to callers.

## 6I - Deployment compatibility and rollback

- Compose currently orders db, migrate, seed, API. Proposed fresh order is
  database health, schema migration, explicit initialization, seed, serving
  workloads. Upgrade substitutes reviewed adoption or verification. Require
  job success and a status gate. Remove bootstrap bindings from API, migrate
  and seed together. Retain the worker, collector and simulator exclusions.
- Helm migration currently references post-install and pre-upgrade. Demo
  references post-install and post-upgrade. Do not assume Compose ordering.
  A post-install job can be too late when installation waits for ready pods.
  Plan a separate prerequisite phase with database and secrets available
  before serving workloads. Verify hook weights, failure cleanup, old/new
  secret availability and retries with and without waiting. Keep demo opt-in.
- Fence old replicas and jobs capable of bootstrap before enabling the new
  writer. Rehearse mixed versions in isolation. Roll back only to a compatible
  build with legacy writes disabled. Otherwise stop serving and reconcile.
  Never undo a committed initialization by deleting its marker.
- CI proposal: validate Compose and rendered default, demo and external-secret
  charts with synthetic values. Exercise clean install, upgrade, retry,
  rollback, two API replicas and unavailable dependencies in disposable labs.
  Verify effective rights, exit codes, readiness and secret-free evidence.
  Existing lint and unit results cannot establish these outcomes.

## 6J - Separate authentication work item

[ADR-003-B](decisions/ADR-003-B-database-backed-authentication.md) records
historical warm-cache behavior in an extracted model. Verify the current
runtime independently. Warm two replicas, disable or rotate through a
separate session, then compare new requests immediately after commit,
after expiry and after restart. Check role and tenant changes, database
outage, pool reuse and requests already in flight separately. Require no
stale authorization for new requests. A lifecycle PASS cannot close this
work item or F-01.

## 6O - Operational rules for review

These rules refine 6C-6I. They are proposals for the later implementation.
AB references identify required observations in the acceptance matrix.

### Authority and first marker (6N.4-6, AB01, AB05, AB12)

A separate installation authority verifies the storage creation record
and allocates an installation ID outside the target database. Its approval
binds issuer, executor, cluster, database, managed schema, volume identity,
installation ID, expected revision, purpose, operation ID and a validity
interval. Require a trusted time source, start inclusive and end exclusive.
Reject missing, expired, revoked or ambiguous evidence. Do not extend
authority on retry. Actual validity and retry limits require a reviewed
deployment profile. Missing limits prevent execution.

The provisioner verifies fresh storage and the migration ledger under
exclusive provisioning control. Only a fresh attestation permits the
transition from UNKNOWN to PENDING. In one transaction reserve the unique
scope, record consumption of the approval ID, append the event and set
revision 1. Enforce uniqueness on the approval ID and operation ID as well
as scope. A concurrent loser reads the committed outcome under separate
status authority. It cannot replace the marker. When the transaction
fails, no marker or consumption event remains. Initialization requires
a distinct grant for that PENDING revision. Existing or restored storage
cannot use this exception. Adoption needs independent approval, a reviewed
inventory and an immutable evidence reference. Never infer freshness
from row counts, a new hostname or absence of a local ledger alone.

Proposed privilege contract. Names below identify functions of the roles,
not newly allocated PostgreSQL identifiers. Deny every unlisted lifecycle
privilege. The schema owner retains table ownership. Each elevated operation
uses a distinct non-login execution owner with no standing memberships,
role administration, schema creation or RLS bypass. No caller may assume it.

| Caller | Only permitted lifecycle operation | Execution owner boundary |
|---|---|---|
| Provisioner | Record fresh scope | Read approved metadata, insert pending state and approval receipt |
| Adopter | Register verified legacy scope | Read restricted inventory, insert adopted state and receipt, no account writes |
| Initializer | Complete pending scope | Lock scope, insert one operator, advance only matching revision |
| Recovery executor | Perform approved repair | Lock scope and target, change only authorized credential or activation fields |
| Receipt verifier | Confirm one authenticated handoff | Release only the matching delivery gate and append its receipt event |
| Status reader | Resolve one authorized operation | Read bounded outcome and revision, no principal fields or credentials |
| API runtime | Read lifecycle readiness | Separate read-only projection of compatibility and readiness only |
| Dedicated migrator | No routine lifecycle operation | Isolated owner-equivalent schema authority during the approved migration window only |
| Seed, worker, collector, simulator | None | No execution, inheritance or delegation of these capabilities |

R01. The recovery controller routes authenticated delivery evidence to the
designated receipt verifier. Give it only the confirmation operation, with a
dedicated execution owner and no general account access. Require current
authority and verify issuer, recipient, installation, target, operation ID,
delivery reference, credential revision, expiry and proof of receipt. Under
lock, recheck all bindings against the pending delivery. In one transaction
consume the receipt, release that gate and append its audit event. Failure
rolls back both changes. Reject stale, mismatched or unauthorized receipts.
A consumed receipt cannot release a second gate. Return no credential.
The verifier cannot issue or rotate credentials, change roles, modify the
disabled flag, initialize accounts or authorize recovery. A disabled account
stays disabled even after a valid receipt. Enforce this boundary regardless
of how logins are allocated. Keep the gate closed from repair commit until
confirmation, including during interruption.

R02. The denial rules above concern normal operation and grants to lifecycle
interfaces. ADR-003 reserves explicit owner-equivalent authority for the
dedicated ctm_migrator job. Record approval, scope, revision, effective
identity, start and end of the window and reviewed schema changes. Restrict
job inputs to approved migrations. Exclude bootstrap secrets, lifecycle
calls and automatic principal provisioning. Isolate migration sessions from
application pools, end the sessions and verify that the temporary authority
is no longer usable after completion, failure or timeout. Block rollout if
this cannot be proven. Do not treat absence of an explicit routine grant
as evidence that an active schema owner lacks effective control. Serving
identities must never acquire this authority.

Mutation owners may append immutable events and delivery records for their
operation only. They cannot modify audit history. Remove default PUBLIC
execution before exposing routines. Check direct, inherited and settable
rights for every role. No new rights accrue to the existing readiness or
authentication owner. Review actual ACLs, ownership and migration authority
before rollout. A schema owner or migrator able to bypass these boundaries
must be isolated from runtime and from normal job credentials.

### Lost replies, replay and HA (6N.7-8, AB06-AB08)

Distinguish outcome lookup from another mutation. Look up only with current,
independent read authority bound to the operation and scope. On an expired
replay deny execution even if the request once succeeded. A verified reader
may receive the original bounded status, never a secret. If revision advanced,
report the historical outcome and current revision separately. Reject a
changed request. An exact completed retry under valid authority may return
ALREADY_INITIALIZED without writing. Never return credentials on replay.

| Point of failure | Before any new mutation |
|---|---|
| Known abort before commit | Confirm rollback, target, fencing and current authorization, then retry within the approved bound |
| Uncertain commit or lost reply | Suspend retries. Reconcile operation receipt, event and revision against the authoritative writer and independent deployment record |
| Failover or promotion | Require evidence of a single writable primary, former writer fencing and sufficient replay of the acknowledged history |
| Missing receipt after promotion, conflicting histories or unknown replication lag | Treat absence as inconclusive. Keep writes blocked and require independent reconciliation |

Record the approved durability policy and evidence of the primary generation
before the operation. Recheck after reconnect and immediately before writing.
A single transaction cannot prove a promoted replica retained a prior commit.
Use a deployment-enforced writer fence that survives reconnects. A client
check alone is insufficient. While the writer or state is ambiguous, withhold
lifecycle readiness. Only confirmed non-commit permits a bounded retry with
current approval. Never replay a completed mutation to repair a stale replica.
A restored clone gets a new reviewed binding. Preserve source history and
reject transferred approvals, including a copied PENDING record.

### Recovery and evidence delivery (6N.9, AB03, AB11)

A rotation grant never implies reactivation approval. Reject a reactivation
request without independent authorization naming the disabled target and
action. Neither recovery nor a failed delivery permits creating a replacement
account. A replacement identity would require a separately reviewed policy.
Under lock verify the target, authority, revision and expiry again.

Commit the repair, its event and a non-secret delivery reference together.
If credential handoff is interrupted, record delivery as unresolved, prevent
use of the undelivered credential through a mandatory activation gate, and
keep the old credential revoked. Never send the credential again from audit
history. Require a separately approved replacement rotation if custody is
uncertain. Authenticated receipt can release the credential gate only for
the approved revision. The disabled flag remains independent. Gate support
must be demonstrated before enabling this recovery method.

On audit transport failure retain the durable event for bounded, idempotent
redelivery under the same event ID. Alert at the approved deadline. A failed
local audit append aborts the mutation. A missing external acknowledgement
does not authorize a second repair. Correlate denials separately.

### Rollout and compatibility (6N.10, AB08-AB10)

Require finite job, lock and readiness deadlines and a retry budget per
deployment. Reject an incomplete profile. One controller owns ordering.
Verify the target, secrets and writer fence first. On upgrade drain and
fence legacy jobs and replicas before migration. Run migration, then either
fresh provisioning and initialization or adoption and verification. Run
approved seed and optional demo only after that gate. Finally release
serving workloads after status verification. Record each exit and revision.

In Compose require successful prerequisite exits and health checks. In Helm
use a separate prerequisite release or pipeline before the serving release.
A hook waiting for readiness of a pod that needs that hook is forbidden.
For mixed versions verify old writers are fenced and rollback targets
cannot restore implicit bootstrap. Exercise wait and no-wait deployments.
Missing secrets, failed jobs, deadline expiry or failed fencing stop rollout.
Preserve diagnostics without secrets and retain committed state. Clean up
only owned disposable job resources after evidence capture. Resume at the
last verified gate with fresh authority and a reconciled revision.
