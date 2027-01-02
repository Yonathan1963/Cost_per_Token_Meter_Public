# F-01 principal authentication function and privileges

FIX-02.3D.24Q3.5B.2 | Proposed design | No deployment approval

Base revision `59740f9e6444dd25995d09a4deb5e624b83d1611`.
Implements the design intent of [ADR-003-B](decisions/ADR-003-B-database-backed-authentication.md)
subject to review. See the [privilege design](DATABASE-PRIVILEGE-DESIGN.md)
and [Q3.4 evidence](regression/F-01/RLS-CONTEXT-AND-AUTHENTICATION-REPORT.md).

## B.1 evidence and limits

The PostgreSQL 16.16 read-only inventory matched selected metadata in
ctm_p03_install and ctm_p04_upgrade. The lab owner of principal is ctm_owner.
RLS is disabled. None of the five tested service logins or ctm_exec_readiness
had effective table or column rights. Runtime and readiness had schema USAGE.
These findings describe the lab. Confirm production grants separately.

The validated UNIQUE constraint and valid B-tree on non-null token_sha256
support equality lookup. Reuse this index. No extra index is proposed.
The constraint does not validate digest format. The inventory read no
principal rows and did not verify query latency or stored digest quality.
The principal_audit trigger references ctm_audit_trigger. Its digest field
reference is a redaction candidate. Verify emitted audit rows separately.
The producer binding foreign key restricts deletion. Disabling an identity
must preserve binding history.

## Function contract

Use one schema-qualified ctm_authenticate_principal(text) per approved
schema. Bind the existing lowercase 64-character hexadecimal digest.
Reject missing or empty credentials before hashing. Reject malformed
digest input without looking up a principal. Keep credentials and digests
out of logs, traces, error details, metrics and returned records.

Return zero or one row with the following ordered text fields. Match
the names expected by the application's Principal constructor.

| Column | Executor SELECT | Returned | Purpose |
| --- | --- | --- | --- |
| principal_id | Yes | 1 | Stable identity |
| name | Yes | 2 | Display name |
| role | Yes | 3 | Endpoint permission checks |
| tenant_id | Yes | 4 | Nullable tenant context |
| token_sha256 | Yes | No | Bound equality predicate |
| disabled | Yes | No | Active identity filter |
| created_at | No | No | Administration only |

Use a static query with explicit aliases and qualified columns. Compare
the stored digest directly to the bound input and require disabled=false.
Require a validated unique key at installation and on drift checks.
Reject multiple rows as an integrity failure. Never select an arbitrary
first match. Validate the returned role and scope before dispatch.

- tenant_admin and tenant_viewer require a non-null tenant identifier.
- operator, finance, auditor and ingest allow nullable tenant_id under the
  observed constraint. Preserve a supplied tenant. A missing tenant does
  not by itself grant global access. Keep producer checks separate.
- system is absent from principal_role_check. Never manufacture a system
  principal from an ingest login. Review the existing Principal.tx mapping
  separately before enabling affected write paths.

## Permissions and installation

Provision ctm_exec_authentication separately as NOLOGIN, NOINHERIT,
NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS.
Require no role memberships or service assumption path. Inventory ambient
PUBLIC privileges separately, including existing helper execution rights.

| Identity | Proposed authority |
| --- | --- |
| ctm_owner | Retain schema and principal ownership |
| ctm_exec_authentication | Own the exact lookup function, schema USAGE and the six column grants above |
| ctm_runtime | Schema USAGE and EXECUTE on the exact lookup signature |
| Other services, readiness executor and PUBLIC | No lookup execution or direct principal access |

1. Validate the schema against the deployment manifest. Check ownership,
   role graph, uniqueness, effective grants and existing signatures. Abort
   on unexpected objects or grants. Keep historical migrations unchanged.
2. In one controlled transaction, grant only the six named SELECT rights
   without grant option. Exclude table-wide SELECT, writes, sequences and
   unrelated dependencies. The executor can read sensitive fields across
   rows, so limit its ownership and keep it inaccessible to workloads.
3. Install SECURITY DEFINER with a fixed search_path of pg_catalog, the
   actual trusted schema, then pg_temp. Qualify the table explicitly.
   Require a verified mapping from session_user to the runtime login.
   Do not rely on current_user, request fields or CTM settings for this.
4. Revoke PUBLIC execution and grant only the reviewed runtime capability.
   Remove temporary CREATE and all temporary provisioning rights before
   commit. Verify the signature, body, owner, path and effective privileges.
   Roll back on mismatch. Repeat installation must preserve object identity.
5. Check both installations independently over TCP. Include denial checks
   with schema USAGE available so missing schema rights cannot mask a grant.

## Application changes and cutover

Replace the direct read in api/auth.py with a fresh primary lookup on each
protected request. Share results only within that request. Remove both
positive and negative cross-request entries. After a committed change, a
new lookup must see the current identity. Use 401 for invalid credentials,
403 for an authenticated but unauthorized operation and a sanitized 503
for failed validation infrastructure or inconsistent identity state.

The inventory found separate paths requiring their own authority.

| Existing path | Required decision before cutover |
| --- | --- |
| api/main.py principals, create_principal, disable_principal | Operator-only listing, creation and disable contracts. Keep created_at in the administrative projection only |
| api/main.py lifespan and cli.py bootstrap | Move privileged initialization to an explicit provisioning path and test startup without principal table access |
| seed.py ensure_principal, bootstrap and seed_demo | Isolate initialization and demo writes from runtime credentials |
| Producer submission | Revalidate current authority in the write transaction under ADR-002, including disable and revoke races |

Do not enable the restricted runtime until those dependencies have tested
replacements. Do not repair startup by broadening the authentication role.
Drain legacy workers before claiming freshness. If rollout fails, keep
affected routes unavailable until a verified path is restored.

## Acceptance evidence still required

Q3.5B.3 should define independent cases for each privilege, schema and
service identity, malformed and inactive inputs, scoped roles, redaction,
pool reuse, concurrent changes, worker consistency and outage recovery.
Measure lookup cost and pool pressure under matched load. Establish
performance budgets before rollout. This design creates no database objects
and does not close F-01.

## PostgreSQL 16 references

- [CREATE FUNCTION and safe definer settings](https://www.postgresql.org/docs/16/sql-createfunction.html)
- [GRANT and column privileges](https://www.postgresql.org/docs/16/sql-grant.html)
