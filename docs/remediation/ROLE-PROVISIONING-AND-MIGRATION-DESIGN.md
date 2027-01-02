# F-01 role provisioning and migration design

FIX-02.3D.23A | Draft for review | Base `9c8dd4008348de7c72a05f752571e017bdbba686`

This proposal implements the boundaries in [ADR-003](decisions/ADR-003-database-role-separation-and-trusted-execution.md)
and the [privilege matrix](DATABASE-PRIVILEGE-MATRIX.md). No SQL is delivered
by this document. F-01 remains open. Migrations 0001 through 0004 stay immutable.

## Separate responsibilities

| Boundary | Responsible identity | Scope |
| --- | --- | --- |
| Cluster provisioning | Authorized platform administrator | Role definitions, membership, credentials, database ownership and approved login mappings |
| Existing installation handover | Authorized current owner or platform administrator | Transfer only an approved inventory of CTM objects in the target database |
| Versioned application migration | Dedicated migrator assuming ctm_owner | Schema ledger, object ACLs, policy and routine changes in the selected application schema |
| Workload startup | Individual service login | Validate identity and required capabilities without repairing permissions |

Keep cluster role creation, login rotation and database ownership changes
outside the application migration runner. Never grant CREATEROLE to the
runner to simplify installation. Do not start a new migration from a service
that still connects as the legacy owner.

## Proposed role mapping

Use the seven ADR names as logical capabilities. The proposed physical
mapping uses NOLOGIN roles and separately provisioned workload logins.
Confirm naming and isolation per cluster before creating any role. Separate
installations on one cluster must not accidentally share memberships.

| Capability | Proposed access path |
| --- | --- |
| ctm_owner | Own managed objects. Only the dedicated migration identity may assume this role during normal operation. |
| ctm_migrator | Dedicated job login through this capability to ctm_owner. Require SET on the full path, no inherited owner privileges and no membership administration. |
| ctm_runtime | API pool for approved reads and narrowly controlled business operations. |
| ctm_usage_writer | Isolated submission interface with its own identity and authenticated principal checks. |
| ctm_grant_admin | Separate authenticated administrative interface with no credentials in serving workloads. |
| ctm_worker | Job pool and dedicated leadership connection using the worker identity. |
| ctm_collector | Meter pool and lease connection using the collector identity. |

Keep service login membership limited to its intended capability. Prefer
inherited service privileges with SET and ADMIN disabled on those edges.
Check direct, transitive and PUBLIC rights, including predefined roles,
database CREATE, trusted schema CREATE, ownership and grant options.
No service may reach owner, migrator or grant administration through role
switching. Never give the API a general-purpose writer connection as a
substitute for a reviewed submission interface. Keep demo and seed credentials
out of ordinary services. Resolve their provisioning separately.

## Provisioning contract

1. Confirm the target database, application schema, environment, PostgreSQL
   version, authenticated principal and intended owner. Validate the complete
   manifest before making changes. Reject name collisions, unowned existing
   roles, unexpected memberships and elevated attributes. Report drift with
   no password, URI, token or raw secret material.
2. Provision only approved missing identities and membership edges. A second
   run must report no change. Separate credential rotation from reconciliation.
   Do not automatically delete, rename, reset or take over an existing role.
3. Configure database connection and schema privileges narrowly. Keep database
   ownership independent of workload logins. Review public schema access and
   shared objects separately. Never transfer an entire shared schema by default.
4. Verify effective identities through each pool and raw connection. Record
   session_user and current_user as approved logical labels. Refuse ambiguous
   pooler mappings or fallback to a shared owner credential.

## Installation paths

### Fresh database

Provision the role graph first. On a dedicated connection, establish and
verify the effective owner and trusted search path before ledger creation
and before each migration transaction. Make the runner aware of the owner
boundary before introducing a new numbered SQL file. Do not rely on a role
switch inside a later migration to fix earlier object creation. Keep the
existing migration lock and checksum checks. Close the privileged connection
on every exit. Verify creation rights and function defaults before exposure.

### Populated database

1. Rehearse on an isolated populated copy. Capture the ledger, object IDs,
   owners, ACLs, dependencies, RLS flags, policies, triggers, sequence links,
   audit chain and invoice state. Identify unrelated objects and exclude them.
2. Prepare a reviewed manifest of schema-qualified objects, including the
   ledger, tables, views, routines by identity arguments and sequence ownership
   dependencies. Include preconditions for each old owner. Avoid cluster-wide
   or database-wide REASSIGN OWNED. Exclude extension-managed objects.
3. Before any real cutover require separate approval, a tested restore point,
   drained writers and bounded lock waits. Transfer approved ownership with
   the authorized handover identity. Verify linked sequences after their
   parent tables. Preserve object IDs, rows, audit history and ledger entries.
4. Validate owner access to the ledger and subsequent migration path before
   resuming workloads. Treat handover and the application migration as separate
   recovery boundaries. Never assume a later rollback undoes a committed handover.

## Candidate next migration

Reserve 0005 as a candidate only after checking the next available version.
Do not add an automatically discovered SQL file until CI, isolated fixtures
and supported deployment paths can supply the required roles. Missing roles
must stop the protected upgrade before ledger mutation. Never silently skip
the migration or mark an incomplete step as applied.

- Check the exact database, schema, current owner, role graph and expected
  object inventory. Avoid hard-coded public schema references.
- Use explicit per-object ACL changes derived from the matrix. Include
  sequences, view dependencies, policy lookups, audit paths and routine
  signatures. Avoid blanket DML, TRUNCATE, function EXECUTE and sequence grants.
- Review existing function ACLs separately from future defaults. Default
  privileges follow the effective creator. Removing default PUBLIC EXECUTE
  for new functions requires a creator-wide decision in the target database.
  Do not assume a schema-local revoke overrides a global default. Where that
  scope is unsuitable, revoke explicitly in the creation transaction.
- Preserve forced RLS and the 0004 default-deny state until trusted interfaces
  and positive and negative tests are ready. Keep grant activation separate.
  CTM context alone must never authorize writes. Do not enable a shared
  system fallback, automatic backfill or a return to raw usage summation.

## Validation and recovery gates

| ID | Isolated exercise | Required evidence |
| --- | --- | --- |
| P01 | Empty provisioning and repeat | Exact attributes and memberships, no second-run drift |
| P02 | Existing role collision or excessive membership | Fail closed before mutation, unrelated roles unchanged |
| P03 | Fresh install under owner authority | Correct owner from ledger creation onward, migration hashes verified |
| P04 | Populated upgrade with unrelated objects | Stable rows, IDs, audit and invoice states, no unrelated transfers |
| P05 | Failure during handover and separately during migration | Verify rollback of each failed unit and state at the last committed boundary |
| P06 | Distinct service logins | Required operations succeed, forbidden DDL, role switches and direct history writes fail |
| P07 | Pool reuse, direct leases and identity mismatch | No authority leakage, ambiguous identity blocks startup |
| P08 | Default ACLs and new objects | Independent creator tests and effective PUBLIC checks |
| P09 | Compatibility and recovery | Baseline suite, separate authorization tests and a rehearsed restore |

Use a dedicated disposable PostgreSQL instance for role-changing tests.
A temporary schema alone does not isolate cluster roles. Obtain separate
approval before provisioning, cleanup or deployment. On failure keep affected
writers paused, inspect state independently and use the approved recovery
plan. Never restore shared owner access as an automatic fallback.

Before activation, approve the administrator and internal writer identities,
pooler and secret mappings, handover manifest and operation-level grants.
Verify Compose, Helm, CloudNativePG and CI independently. The 141-test
baseline and M04-05 through M04-10 remain separate evidence requirements.

PostgreSQL 16 references: [SET ROLE](https://www.postgresql.org/docs/16/sql-set-role.html),
[ALTER DEFAULT PRIVILEGES](https://www.postgresql.org/docs/16/sql-alterdefaultprivileges.html)
and [REASSIGN OWNED](https://www.postgresql.org/docs/16/sql-reassign-owned.html).
