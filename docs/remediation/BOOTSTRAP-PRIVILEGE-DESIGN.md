# Bootstrap privileges and execution authority

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Source commit `5f67cf15b0c49022fd48f8bc5f0863eb27ad7e46`. Static inventory 11L
`57db461fbfd6a4ae31613937e240e4096f06c788a9f098adc0e6370ed9a084fa`.

## 11M.1-2 | Scope and precedence

Use the [acceptance matrix](regression/F-01/BOOTSTRAP-PRIVILEGE-ACCEPTANCE-MATRIX.md)
with the [persistent design](BOOTSTRAP-PERSISTENT-SCHEMA-DESIGN.md),
[decision contract](BOOTSTRAP-DECISION-CONTRACT.md) and
[lifecycle rules](BOOTSTRAP-LIFECYCLE-DESIGN.md). No migration or grant is issued here.

| Decision | Constraint carried forward |
|---|---|
| ADR-003 | Separate schema ownership, migration, serving duties and trusted execution. |
| ADR-003-A | Keep readiness narrow. Verify lifecycle compatibility before expanding any existing projection. |
| ADR-003-B | Authentication identifies an application principal. Require a separate grant for privileged changes. |
| ADR-003-C | Check the static login mapping on every actual connection path. |
| ADR-003-D | Validate the source and effective binding independently, including inherited configuration. |
| ADR-003-E | Simulator receives no database login or bootstrap binding. |
| ADR-003-F | Preserve initialization history, require separate recovery authority and verify R01-R03. |

## 11M.3-5 | Identity boundaries

Map each approved caller to an authenticated login and an exact routine signature.
Capture installation, generation, database, path, replica, backend, session user,
effective user and role OIDs at checkout, before elevation and on return.
Revalidate on reuse, reconnect and promotion. Within a definer routine the
effective identity changes. Preserve independent evidence of the original
caller and application authorization. Reject caller-supplied identity assertions.

Use one non-assumable NOLOGIN function owner per elevated operation. Give it
only the dependencies below. No standing memberships, role administration,
schema creation, superuser, replication, database creation or RLS bypass.
No routine owner owns the data tables. Keep schema and table ownership with
the isolated schema owner. Review the migration exception in 11M.16.
Physical names for new roles and the initial application operator role remain open.

## 11M.6-7 | Proposed object access

The entries below bound the rights of internal execution owners. Ordinary callers
get only connection, trusted schema usage and execution of their allowed signature.
A dash denies access. R means scoped read, I insert, U conditional update.
No grant option. Reject unlisted access, including deletion, truncation,
trigger installation, references and direct sequence use by callers.

| Execution duty | bootstrap_scope | bootstrap_operation | bootstrap_approval_consumption | bootstrap_event | bootstrap_delivery_receipt | Principal or gate |
|---|---|---|---|---|---|---|
| Provision | I | I | I | I | - | No account access |
| Adopt | I | I | I | I | - | Restricted inventory projection |
| Initialize | R U | I | I | I | - | Insert one approved operator |
| Recover | R U | I | I | I | - | Target revision and approved credential fields only |
| Reactivate | R U | I | I | I | - | Target activation flag under separate authority |
| Verify receipt | R | R | - | I | I | Release one matching delivery gate only |
| Read status | R | R | - | - | - | None |
| Read readiness | R | - | - | - | - | Independent health projection only |
| Administer | - | - | - | - | - | Approved administrative interface only |

Limit scope reads to bound keys, generation, state, compatibility and revision
as required by the individual action. Initialization may change PENDING to
INITIALIZED once. Later transitions advance the revision without resetting
origin, installation or initialization references. Limit operation reads to
binding checks and authorized output. Inserts use immutable approved fields.
No raw proof, token, credential digest or whole account image in lifecycle rows.

Keep the delivery gate distinct from immutable operation results. Its physical
location, credential revision predicate, lock privileges and target columns
must be settled before DDL. Where a row lock requires update privilege, identify
an approved column or redesign the locking path. Never silently widen a read
projection. Review predicates, returned columns, generated keys, constraints,
types and helper routines. Permit sequence USAGE only for a documented generated
key dependency of a specific owner. No general sequence reset or enumeration.

## 11M.8-10 | Execution and privilege closure

Prefer SECURITY INVOKER where existing rights suffice. For an approved
SECURITY DEFINER boundary, pin pg_catalog and trusted non-writable schemas,
put pg_temp last and qualify objects and overloads explicitly. Bind values,
exclude caller-selected SQL and reject ambiguous signatures. Publish the routine,
remove PUBLIC execution and grant its exact signature together in one transaction.
Review replacements, creator-specific global and schema defaults, existing grants,
temporary objects and all nested calls before exposing the interface.

For each login and each owner enumerate direct grants, inherited paths, SET ROLE
chains, ADMIN options, object grant options, PUBLIC, ownership, schema CREATE,
default privileges, RLS policy applicability and bypass. Check table-level rights
before trusting column restrictions. Reject any alternative path to execution,
delegation, object replacement or data access. Recheck after deployment and
revocation, including old sessions. An unknown path blocks release.

PostgreSQL 16 references for later implementation include
[function security](https://www.postgresql.org/docs/16/sql-createfunction.html),
[membership](https://www.postgresql.org/docs/16/role-membership.html),
[privileges](https://www.postgresql.org/docs/16/ddl-priv.html) and
[locking reads](https://www.postgresql.org/docs/16/sql-select.html).

## 11M.11-12 | Provision, adopt and initialize

Require an authenticated issuer, authorized executor, purpose, operation,
request, canonical storage, lineage, generation, expected revision, trusted time
and unrevoked approval. Check the complete ledger, exclusive control and
independent claims again immediately before reservation. P9 authorizes review only.
A verified new store may receive one PENDING marker at revision 1. Empty,
restored, conflicting or unknown storage cannot substitute for fresh proof.
Adoption needs independent legacy evidence and preserves all account history.

Initialization requires a different, current grant for the exact pending scope.
Serialize the two uniqueness keys on creation. For updates lock scope then targets
in stable order. Commit the operation, single-use consumption, transition and
one matching success together. Require exact affected counts. Hold uncertain
outcomes for reconciliation. Only confirmed aborts permit bounded revalidated retry.

## 11M.13-14 | Recovery, delivery and lookup

Lockout never authorizes fresh initialization. Rotation preserves roles and
disabled state. Reactivation needs separate approval even after successful repair.
Revoke the prior credential and gate the replacement. Unknown custody requires
new approval and replacement without secret replay. An independent verifier
binds issuer, delivery, target, gate, operation and credential revision. Release
and confirmation event commit together. Preserve the original transition success.

Authorize status before lookup. For an exact match expose only bounded outcome,
historical revision and current revision. Return the same denial for unauthorized
known and unknown IDs. Never retry a mutation through a read interface.

## 11M.15 | API and administrative policy

Keep ordinary traffic and authentication separate from privileged administration.
API readiness receives a restricted compatibility and readiness projection.
S5 is eligibility only. Do not initialize on startup or use liveness as mutation
authority. Remove inherited bootstrap inputs before cutover.

For AB12c use an isolated administrative caller and a separate routine owner.
The proposed positive fixture disables one approved synthetic non-bootstrap
account. Bind actor, target, action, scope, revision, request, validity and
revocation. Require independent policy approval before enabling this fixture.
Reject self-escalation, role changes, last-operator lockout and all lifecycle
operations. Check pooled sessions again after withdrawal. Record a bounded
correlation event for success, denial and failure. Existing principal creation
requires its own policy decision. No implied permission follows from this example.

## 11M.16-18 | Migration, audit and service isolation

Treat the dedicated migrator as owner-equivalent during an approved isolated
window. External controls must restrict identity, input, artifact, ledger,
scope and duration. No pooled login, bootstrap input or routine lifecycle work.
Prove session termination and withdrawal after success, error, disconnect and
timeout. Missing withdrawal evidence blocks rollout.

Inspect actual trigger attachments, dependent routines and effective owners.
Complete earlier locks before audit entry. Require one durable local success per
transition and revision. Roll back on local append failure. Correlate denials
outside aborted work. Bound downstream retries by deadline and stable event ID.
Test redaction of old, new and nested values. Hold audit reuse pending ordering proof.

Review API lifespan, CLI migrate and seed bootstrap calls before cutover.
Worker leadership and collector leases need separate raw and pooled evidence.
Seed, worker and collector have no lifecycle interface. Simulator receives no DB
binding. Keep ordinary application privileges subject to the existing duty design.

## 11M.19-20 | Release decision

Require positive and negative observations for every enabled path and replica.
Unresolved grant sources, operator policy, issuing authority, fencing, durable
claims, physical gate storage, role names, signatures, column lists, audit
serialization and cutover remain OPEN. The independent H.15 review requires
execution evidence. No approval to deploy, migrate or activate follows here.

## 11N-R1 | Execution boundaries and evidence

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Review 11N SHA256 `62bc2ba0e771b5e14177807337d7271a0c7f9023c336abd33863518bca99ee4b`.
These refinements govern the earlier logical grid. No physical grant follows from it.

### 11N.7 | Dependency record per owner

Before DDL, bind every action to a versioned signature, owner OID, caller set,
predicate columns, changed columns, returned fields, generated key source,
sequence rights, types, helper calls, triggers and applicable row policies.
Record an explicit reason for each dependency. Reject incomplete records.
Use the following minimum review for the nine grid rows.

| Owner | Required dependency check | Forbidden expansion |
|---|---|---|
| Provision | Independent storage claim, ledger and unique keys, return marker revision | Account access |
| Adopt | Restricted legacy inventory and evidence reference | Principal mutation |
| Initialize | Pending scope key, generation, revision and operator insert | General account update |
| Recover | Locked target identity, disabled flag, credential revision and gate | Role or activation change |
| Reactivate | Locked target, approved activation flag and revision | Credential rotation |
| Verify receipt | Matching operation, target, gate and delivery revision | Principal write or second release |
| Read status | Authorized exact binding, bounded outcome and two revisions | Arbitrary operation enumeration |
| Read readiness | Compatibility, state and continuity projection | Base-table access by API |
| Administer | Approved target class, eligibility and conditional disable | Usage grants and lifecycle writes |

Require positive execution with just the approved dependencies, then remove
one dependency at a time in isolated fixtures. A generated ID does not imply
permission to read other keys or reset a sequence. Avoid broad return lists.

### 11N.8 | Locking and gate storage

Propose a separate protected gate record keyed by scope, operation and credential
revision with immutable target binding and conditional release. Physical placement,
owner, lock columns and relation count require a schema decision before DDL.
The existing five-relation grid remains unchanged. Verify the scope and target
predicate again under lock. Require one affected row for each intended change.
Receipt verification locks the gate without authority to update the scope.
If this cannot be expressed with narrow rights, stop and redesign. Do not
grant a general update solely to satisfy a lock. Bound waits and prove release.

### 11N.9 | Helper identities

For every call edge record the exact resolved signature, trusted schema, owner,
invoker or definer mode and permitted effective identity. Compare authenticated
and effective identities before entry, within each helper and after return or
error. Deny unexpected overloads and prevent pooled identity carryover.

### 11N.10 | Publication

Require atomic publication of each reviewed signature and its permissions.
Observe from independent ordinary and formerly authorized sessions before,
during and after first publication, replacement and rollback. Include a fresh
snapshot after each commit. Old signatures must be removed or inaccessible
at cutover. Check creator defaults and final catalogs as well as actual calls.

### 11N.11 | Withdrawal

Evaluate inheritance, role assumption and delegation independently and in
combination. NOLOGIN alone does not establish non-assumability. Remove each
alternate route and verify old and new sessions. Compare routine and table
owners separately. Residual or unknown reachability blocks release.

### 11N.12 | Owner-equivalent window

Reject bootstrap inputs before granting migration authority. During the window
use an independent controller to restrict the approved artifact and reject
lifecycle requests before dispatch. Ordinary object permissions alone are
insufficient evidence for owner-equivalent execution. On every exit capture
backend identity and start time, withdrawal record, termination and an
independent failed reuse check. Missing proof blocks rollout.

### 11N.13 | Separate grants

The fresh control creates only one PENDING marker at revision 1 with matching
operation, consumption and success. No principal is inserted. For each stage
use equivalent starting snapshots and repeat with the wrong caller grant.
Keep scope facts fixed and bind each trial to its actual actor. Never reuse
a consumed approval. Existing or restored storage cannot take the fresh path.

### 11N.14 | Receipt independence

Bind verifier identity independently of the issuer, repair actor and delivery
sender. Reject the same actor even through another login. Resolve concurrent
receipts against one locked gate. Exactly one release and confirmation event
may commit. A duplicate cannot create a second success. Unknown custody
keeps the gate closed despite late evidence and requires approved replacement.

### 11N.15 | Administrative policy decision OPEN

Propose that only an independently authorized application administrator can
disable an eligible non-bootstrap target. A usage-grant administrator has no
such implied power. Ratify target class, eligibility, scope and emergency
handling before execution. For V17 demonstrate authorization on the same
eligible target with a second eligible operator present. Remove only that
survivor in a separate fixture. A generic target denial cannot prove the guard.

### 11N.16 | Concurrent administration

Propose a shared per-installation serialization point for all eligibility
changes, including recovery and administrative writers. Its physical mechanism
and authority remain open. Acquire it before target checks and follow the
approved global lock order. Re-read eligibility, revision and current approval
after waiting. Reject a change that would remove the last eligible operator.
Require a defined ordering between revocation and the final mutation decision.
Withdrawal effective before that decision must abort the mutation. If ordering
through commit is uncertain, block completion pending reconciliation.

### 11N.17 | Audit failure domains

A failed mandatory local append aborts the mutation. Send bounded denial
evidence through an independently durable channel outside the aborted work.
On channel failure deny further privileged work, raise an independent alert
and require reconciliation. Do not report a durable refusal without evidence.
After commit retain the original success and consumption. Redeliver only
the original event with its stable ID, finite budget and deadline. Never
repeat the protected mutation or release credentials as part of redelivery.

### 11N.18 | Service evidence

Record per-replica observations for pool checkout, reuse and reconnect, and
separate raw leadership and lease paths. Record absent paths explicitly.
Do not infer simulator isolation from a different service. Cross-references
in the matrix are secondary unless listed in the Parent column.
