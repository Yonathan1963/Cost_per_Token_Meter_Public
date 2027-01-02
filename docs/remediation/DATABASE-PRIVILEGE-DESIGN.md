# F-01 PostgreSQL privilege design

FIX-02.3D.24P | Proposed | PostgreSQL 16 | Base `3168f5e42563f29d493a9f08e0d5266b6c510e82`

This document proposes an access contract for isolated validation. F-01 remains
open. No SQL, deployment, provisioning or billing change is authorized here.

## Scope and evidence

Apply [ADR-003](decisions/ADR-003-database-role-separation-and-trusted-execution.md),
[ADR-002](decisions/ADR-002-usage-producer-authorization.md), the
[operation matrix](DATABASE-PRIVILEGE-MATRIX.md) and the
[provisioning design](ROLE-PROVISIONING-AND-MIGRATION-DESIGN.md).
The matrix describes work an endpoint needs to perform. Each SQL privilege
requires a specific caller, operation, object and acceptance test.

| Role lab exercise | Observed result | Remaining question |
| --- | --- | --- |
| P06-A | Five TCP logins inherited one capability each. All 35 attempted switches to functional roles failed. | Verify actual pool and direct connection mappings. |
| P06-B | Five logins each received 191 denials (955 total, SQLSTATE 42501). TEMP and public schema USAGE were available. | Schema denial can mask underlying object privileges. |
| P06-C | Temporary schema USAGE, SET LOCAL ROLE and 192 denials per identity (960 total) across P03 and P04. Rollback and independent checks passed. | The administrator remained session_user. Test login-dependent checks in separate authenticated sessions. |

Each schema had nine PUBLIC-executable functions and two restricted functions.
Four context helpers ran. The audit append call reached an audit_log permission
denial. Implicit temporary schema lookup selected the temporary relation.
Explicit pg_temp last selected the application relation. These results establish
neither successful business operations nor tenant isolation under positive grants.
Zero-row DML probes do not exercise row triggers or prove row-level enforcement.

## Grant boundary

Use the seven functional roles already defined. Provision identities separately.
Allow CONNECT only to the intended database under an approved database access
plan. Inventory effective PUBLIC CONNECT and TEMP before considering changes
that could affect other consumers. Leave both unchanged in the first exercise.

- ctm_owner owns the managed schema, ledger and application objects. Keep it
  NOLOGIN. Use the dedicated migration login via ctm_migrator with explicit
  owner assumption before managed DDL. Keep the migration lock and checksums.
- Bind each service login to exactly one capability with INHERIT enabled,
  SET and ADMIN disabled on that membership. Grant to the capability only.
  Deny service DDL in trusted schemas, ownership, grant options, role
  administration, BYPASSRLS, TRUNCATE and unrestricted sequence operations.
- Grant USAGE only on schemas containing approved entry points. Remove
  unapproved PUBLIC execution before exposing a schema. Deny direct table,
  column, view, sequence and routine access unless explicitly listed.
  Check inherited rights and grants through PUBLIC after every change.

### First proposed allowlist

The first proposed application operation is a
schema-qualified, zero-argument readiness function returning the maximum
installed migration version as one integer. Use a fixed SQL body without
dynamic SQL. Expose no names, timestamps, checksums or ledger rows.

| Principal | Proposed rights per managed schema | Explicit negative controls |
| --- | --- | --- |
| ctm_runtime | USAGE and EXECUTE on ctm_ready_version() | Direct ledger SELECT including version, INSERT, DDL and all protected reads fail |
| ctm_usage_writer | No readiness or application object grant | Readiness, raw evidence writes and grant changes fail |
| ctm_grant_admin | No readiness or application object grant | Readiness, usage submission and direct grant changes fail |
| ctm_worker | No readiness or application object grant | Readiness, invoice changes and source replacement fail |
| ctm_collector | No readiness or application object grant | Readiness, usage reads and finance writes fail |

Prefer an invoker projection when callers may read the underlying columns.
For this scalar-only contract, propose a dedicated NOLOGIN function owner
with schema USAGE and SELECT(version) on schema_migrations only, apart from
ownership of its own function. It must have no service members or service
login, no owner escalation, no table ownership and no privileged attributes.
This would be an additional internal execution role outside the seven
functional roles. Require a reviewed ADR-003 addendum and separate provisioning
approval before creating it. Never substitute ctm_owner or an administrator.
Review how the migration authority can install and replace the function.
If ownership transfer requires temporary schema CREATE, constrain it to the
installation transaction and verify its removal before commit.

### Later operations, disabled pending review

Proposed interfaces below describe business operations. No wildcard EXECUTE,
general SQL dispatcher or direct service DML follows from this list.

| Capability | Candidate controlled operations | Required bounds |
| --- | --- | --- |
| ctm_runtime | Verify principal, read approved projections, manage registry, run finance and invoice operations | Preserve all 19 registry gates, field allowlists, tenant and parent checks. Separate principal disable, finance and operator authority. No token hashes or arbitrary RETURNING. |
| ctm_usage_writer | Submit and replay observations, record conflicts, claims and exact authorization attribution | Authenticate the submitting principal, validate the entire batch and lock the exact grant. No binding changes, self-approval, coverage or resolution writes. |
| ctm_grant_admin | Create binding, issue revision, revoke once with reason | Separate authenticated administrative channel. Validate actor, time, binding and revision. No usage submission or history deletion. |
| ctm_worker | Roll up derived usage, allocate energy, record job and quality results | Bound window and source, preserve observations, block unresolved billing. Keep leadership connections separate. |
| ctm_collector | Read assigned meter configuration, append readings, maintain counter, status and assignment state | Validate assigned resources and permitted fields. Isolate lease sessions. No general registry, usage or billing access. |

Keep seed, simulator, workbook import and migration credentials outside serving
pools. Review their distinct callers, COPY, replacement and attribution before
activation. Existing Python paths still issue direct SQL. Switching them to the
above allowlist prematurely would break operations.

## Trusted execution and data integrity

1. Use invoker rights by default. For each necessary SECURITY DEFINER routine
   review its exact signature, owner, body, dependencies, caller grants and
   failure behavior. Separate audit, submission and administration authority.
   Deny service membership in execution roles. Record each additional role
   and provisioning path before use. Pin search_path to pg_catalog, the
   actual trusted application schema, pg_temp in that order. Qualify objects,
   exclude writable schemas and verify stored settings after installation.
2. In a definer routine current_user identifies the function owner. Verify
   session_user against a dedicated login mapping and authenticate application
   principals independently. Reject ambiguous shared pool identities. Require
   a reviewed trusted identity handoff before enabling protected writes.
   CTM settings, submitted IDs and source labels cannot authorize a request.
   Test spoofed context, cross-tenant keys, disabled principals and pool reuse.
3. Preserve forced RLS. Keep the three migration 0004 tables at zero policies
   until each operation has reviewed executor-specific USING and WITH CHECK
   rules. Test both old and new parent links. Check policy subqueries and
   security-invoker dependencies of v_usage_eot and v_usage_energy. Do not
   widen base-table access merely to satisfy a view.
4. Follow [M04-05 through M04-10](MIGRATION-0004-DESIGN.md). Lock principal,
   binding and grant revisions in a consistent order. Recheck status and
   eligibility with a fresh server clock after waits. Hold locks to commit.
   Reject mixed unauthorized batches atomically. Test disable and revoke
   races with independent connections. Include the privileges required by
   locking reads without granting unrestricted updates to service logins.
5. Give services no direct audit_log writes or callable generic audit append.
   Preserve trigger bindings. Review a dedicated audit executor with only
   the required chain-head read, append columns and sequence access. Restrict
   invocation to approved trigger paths and typed business operations.
   Derive actor from verified context, redact sensitive fields, preserve
   chain serialization and fail the business transaction on audit failure.
   Replace the direct allocation audit call before withdrawing its access.
   Check pue_reading coverage independently.
6. Review defaults, identity and serial dependencies individually. Grant
   USAGE on a named sequence only where the executor needs it. Never use
   nextval or setval as rollback-only probes. Sequence advances can survive
   transaction rollback. Use disposable fixtures for generated-ID tests.

## Existing and future routine ACLs

For each schema inventory exact routine signatures and callers. Revoke PUBLIC
EXECUTE on the four context helpers only with explicit grants to required
policy and function callers. Restrict ctm_audit_append to trusted callers.
Remove public execution of ctm_audit_trigger, ctm_audit_immutable,
ctm_invoice_guard and ctm_policy_end_guard. Preserve the two existing
restrictions on ctm_usage_auth_immutable and ctm_usage_grant_guard.
Exercise trigger creation and actual events separately. Check API, worker,
collector and migration dependencies before any persistent change.

For each actual creator, review database-wide function defaults for that
creator before changing them. A schema-only default revoke cannot cancel
global PUBLIC EXECUTE. Default changes do not repair existing ACLs. Revoke
PUBLIC in the creation transaction and grant only exact reviewed signatures.
Test both replacement and new overloads. Check defaults under each creator
independently, including any newly approved executor. Avoid unrelated schemas.

## Validation sequence and release gates

- Q1: In P03 and P04, use rollback-only grants to test existing helper ACLs.
  Temporarily revoke PUBLIC EXECUTE on the four context helpers, grant schema
  USAGE to all five capabilities and EXECUTE on ctm_role() only to ctm_runtime.
  Expect one successful helper call and 19 denials per schema. Treat the
  helper output as context only. Verify effective ACLs, negative controls and
  independent restoration. No new role or permanent schema change is needed.
- Q2: After approval of the execution identity, test readiness on empty and
  populated installations. Expect version 4 on both current fixtures.
  Verify direct ledger denial and all four other services denied. Repeat
  under actual logins in a separately approved isolated committed fixture.
  A second connection cannot validate uncommitted grants.
- Q3: Add one reviewed operation at a time. Pair every success with wrong
  service, tenant, actor and state tests. Verify rows, audit chain, RLS,
  sequences, grants and ledger against expected changes. Keep P06 open
  until required work succeeds under each genuine login.
- P07-P09: Verify pools, leases, defaults, deployment mappings, restore and
  compatibility. Run the 141-test baseline and separate authorization tests.
  Record new results separately. Preserve migrations 0001-0004 and archived
  evidence. Require explicit approval for any persistent change or rollout.

On mismatch stop, roll back the test unit and compare state independently.
Do not restore shared owner credentials or fall back to raw usage summation.

## PostgreSQL 16 references

[Function security](https://www.postgresql.org/docs/16/sql-createfunction.html),
[default privileges](https://www.postgresql.org/docs/16/sql-alterdefaultprivileges.html),
[row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html),
[locking reads](https://www.postgresql.org/docs/16/sql-select.html).
