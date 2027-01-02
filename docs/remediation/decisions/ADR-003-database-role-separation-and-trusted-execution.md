# ADR-003 - Database Role Separation and Trusted Execution

> Historical design record. What the application does today is in the [decision index](README.md).

Accepted on 2026-12-19 for F-01 (option C). Implementation and activation remain pending.

## Context and evidence

At commit `6bbe23a0fd59d141faa1490fb9827fd0dc1832db`, FIX-02.3D.17 through
D.19 identified the following boundaries.

- Compose gives migration, seed, API, worker and collector the same database
  URL expression. The bootstrap script assigns database ownership to that login.
- Helm references a common database helper. Python uses a common connection
  setting for pooled and direct connections. The inventory did not inspect
  live cluster identities, overrides or pooler mappings.
- The isolated migration runner owned the inspected objects despite having
  no database ownership or role memberships. Migration 0004 forced RLS with
  zero policies on three tables and revoked PUBLIC privileges on its objects.
  Nine earlier functions retained PUBLIC EXECUTE. Review their callers and
  effects individually. These observations describe the isolated fixture.

[PostgreSQL 16 row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html)
allows owners to change policies and disable RLS. Trigger checks alone
(option A) leave that authority with the shared identity. Separating migrations
alone (option B) still combines administration, ingestion and background work.

## Decision

Adopt seven functional roles. The following limits guide the privilege matrix.
They do not grant any rights or prescribe seven reusable passwords.

| Role | Responsibility | Boundary |
| --- | --- | --- |
| `ctm_owner` | Own the application schema and managed objects | NOLOGIN. No service membership or application credentials. |
| `ctm_migrator` | Apply reviewed schema changes under explicit owner authority | Dedicated migration job only. Treat as owner-equivalent. |
| `ctm_runtime` | Serve authenticated API operations | No producer grant administration or direct writes to protected usage history. |
| `ctm_usage_writer` | Submit validated observations through a controlled entry point | No self-authorization, history edits or direct grant changes. |
| `ctm_grant_admin` | Issue and revoke producer grants through audited operations | No usage submission, SQL role administration or unrestricted table writes. |
| `ctm_worker` | Run scheduled rollups, allocation and quality jobs | Only required job operations. Preserve source evidence and lineage. |
| `ctm_collector` | Maintain collection leases and persist measurements | No billing, producer administration or general usage ingestion. |

Provision logins separately from application principals. Give each workload
only its required capability. Prevent service access to owner and migrator
rights through direct grants, inherited memberships and SET ROLE paths.
Exclude superuser, BYPASSRLS, role creation, database creation, replication
and creation in trusted schemas from service identities. Keep provisioning
authority outside the application. Review database ownership separately.

## Trusted execution

- Route workload credentials through separate deployment settings and pools.
  Include direct lease connections. Keep administrative and migration secrets
  outside serving workloads. Never select credentials from a request field.
- Authenticate the caller at a trusted boundary. Bind actor, tenant and role
  to the transaction. Treat custom CTM settings as context only. A caller
  able to set them must gain no new authority. Require independent checks of
  service identity and authenticated principal at the protected entry point.
- Follow [ADR-002](ADR-002-usage-producer-authorization.md) for exact grants,
  principal status, scope validation, atomic batch rejection and attribution.
  Lock principals, bindings and revisions in the documented order. Recheck
  eligibility using a fresh server timestamp after waiting, through commit.
  Keep [billing ownership](ADR-001-usage-source-ownership.md) independent.
- Reserve seed, simulator, workbook and derived rollup paths for explicit
  internal identities. Require applicable grants and preserve provenance.
  A source label or system context alone confers no authority.
- Deny arbitrary DML and TRUNCATE on protected history. Prefer invoker rights.
  Any privileged routine requires separate review of its least-privileged
  execution identity, caller checks, forced RLS behavior, fixed trusted
  search path with pg_temp last and explicit EXECUTE allowlist. Revoke PUBLIC
  in the creation transaction. See [PostgreSQL function security](https://www.postgresql.org/docs/16/sql-createfunction.html).
- Record authenticated actors, decisions and revisions without credentials
  or raw payloads. Validate audit append behavior and prevent direct history edits.

## Rollout and acceptance

1. Map every SQL path to a role, including authentication, principal disable,
   audit, sequence access, lease connections, imports and invoice operations.
   Specify the administrator identity, trusted writer interface and login
   mappings before activation. Account for the extra pools and secret rotation.
2. Keep migrations 0001-0004 unchanged. Separate cluster role provisioning
   from versioned schema changes. Rehearse ownership transfer, default ACLs,
   existing dependencies and recovery on populated isolated databases.
3. Test effective rights with distinct non-owner logins. Cover allowed work,
   forbidden cross-role operations, context spoofing, connection reuse,
   rollback, revocation races and [M04-05 through M04-10](../MIGRATION-0004-DESIGN.md).
   Retain the 141-test regression baseline and separate acceptance evidence.
4. Verify Compose, Helm, pooler and CI mappings for each supported mode.
   Confirm effective identities in an isolated deployment before cutover.
   Keep the protected path disabled if checks fail. Preserve historical
   evidence and block unresolved billing. Never restore shared owner access
   or raw summation as an automatic fallback.

This decision leaves F-01 open. It authorizes no provisioning, deployment
or change to a running database.
