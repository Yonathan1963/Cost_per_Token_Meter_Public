# ADR-003-A: Dedicated execution role for database readiness

> Historical design record. What the application does today is in the [decision index](README.md).

FIX-02.3D.24Q2.1 | Option C selected | Implementation pending

Extends [ADR-003](ADR-003-database-role-separation-and-trusted-execution.md)
and the [privilege design](../DATABASE-PRIVILEGE-DESIGN.md) at
`87e500c5bffb570faa5ac8fd6815ec59a0783753`.

## Decision and scope

Keep the seven functional roles. Add one internal function owner,
`ctm_exec_readiness`, solely for `ctm_ready_version()` in each approved
application schema. No additional workload login or credential is needed.
This exception to the general ownership rule covers only that signature.
The schema, migration ledger and other managed objects retain their owners.

Option A would expose individual ledger versions to the API. Option B would
execute with application owner authority. Option C limits both the caller's
result and the function owner's access at the cost of a separate provisioning
and maintenance procedure. Do not reuse this identity for audit or ingestion.

Q1 verified selective execution of existing helpers under SET LOCAL ROLE
in P03 and P04. Both matrices passed and the grants rolled back. Q2 must
independently prove the new function contract under actual service logins.

## Authority after installation

| Identity | Allowed access | Required exclusions |
| --- | --- | --- |
| ctm_exec_readiness | Own the exact function, schema USAGE and column SELECT(version) on the corresponding schema_migrations | No table ownership, other ledger columns, writes, sequences, schema CREATE or grant options on dependencies |
| ctm_runtime | Schema USAGE and EXECUTE on the exact zero-argument function through its capability | No direct ledger read, including version, or ability to grant execution |
| ctm_usage_writer, ctm_grant_admin, ctm_worker, ctm_collector | No readiness access | Deny execution even when schema USAGE is available |
| PUBLIC | No execution on the function | No indirect access through other roles or wrappers |

Require NOLOGIN, NOINHERIT, NOSUPERUSER, NOCREATEDB, NOCREATEROLE,
NOREPLICATION and NOBYPASSRLS. No password. No standing role memberships
in either direction. Verify effective rights, including PUBLIC defaults,
predefined roles and transitive paths. No service may assume this owner.
Function ownership retains intrinsic management authority. The service
allowlist applies to workload callers.

## Function contract

- Use a schema-qualified SQL SECURITY DEFINER function with no arguments,
  returning one integer. Compute pg_catalog.max(version) on the explicitly
  qualified ledger. Use fixed SQL without dynamic identifiers or caller input.
- Pin search_path to pg_catalog, the specific trusted application schema,
  then pg_temp. Qualify ledger and aggregate independently of caller settings.
  No caller-controlled schema, CTM context or session value selects a ledger.
- An empty ledger returns NULL. Missing objects, denied access, NULL or an
  unexpected version must leave the caller unready. Do not expose SQL error
  details, names, timestamps, checksums or ledger rows through the API.
- Compare with the expected version for the release. A matching maximum
  alone cannot prove migration completeness or checksum integrity. Retain
  the independent migration checks and existing readiness conditions.

## Installation and maintenance

1. Provision the cluster role separately under an authorized administrator.
   Reject unverified existing identities and unexpected rights. Inventory
   the target schema, existing signatures, overloads, owner and creator ACLs.
2. Use a reviewed, transaction-scoped installation path. A candidate for the
   lab is an authorized administrator granting temporary schema CREATE to the
   executor, assuming that role locally and creating the exact function.
   Revoke PUBLIC EXECUTE immediately and grant EXECUTE to ctm_runtime only.
   Restore the administrative identity and remove temporary CREATE before
   commit. Roll back on any mismatch.
3. Recheck owner, stored body, search_path, security mode, effective grants
   and role graph. Verify unrelated objects are unchanged. Apply the same
   controls to replacement. Reject unexpected overloads and signature drift.
4. Production activation requires a separately reviewed installation and
   replacement procedure. The existing migrator-to-owner path alone does
   not authorize assuming the executor. Never add a standing service path
   or put administrator credentials into a workload.

## Q2 acceptance gates

- First rehearse in the isolated role lab with rollback. Use P03 and P04
  independently. Check version 4 on each current fixture, four denied service
  calls per schema, and direct ledger denial for all five services.
  Give negative controls schema USAGE so function permissions are tested.
- Verify the executor can read only the required ledger column. Check
  unrelated data, DML, DDL, SET ROLE and grant options separately. Test
  altered caller search paths, temporary name collisions and context changes.
  Test empty, mismatched and unavailable ledgers in separate fixtures.
- Capture the original role graph, ACLs, schema objects, ledger, data,
  audit, sequence state and control marker. Independently confirm restoration
  after rollback, including absence of newly created test objects.
- Real TCP sessions need committed fixtures. Obtain separate approval before
  provisioning or committing them. Verify role mapping, repeat installation,
  replacement, pool reuse and recovery before rollout.

This decision records design intent only. It authorizes no provisioning,
database change, deployment or edit to migrations 0001-0004. F-01 remains open.

## PostgreSQL 16 references

[CREATE FUNCTION](https://www.postgresql.org/docs/16/sql-createfunction.html)
and [ALTER FUNCTION](https://www.postgresql.org/docs/16/sql-alterfunction.html).
