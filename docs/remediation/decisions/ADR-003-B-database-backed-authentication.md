# ADR-003-B - Database-backed authentication and principal freshness

> Historical design record. What the application does today is in the [decision index](README.md).

FIX-02.3D.24Q3.5A | Proposed option C | Pending review and implementation

Base revision `3dd01591449b8abcfb0f12c79de88d97964bfd9f`.

## Why freshness matters

The [Q3.4 report](../regression/F-01/RLS-CONTEXT-AND-AUTHENTICATION-REPORT.md)
records 208 successful pooled context transactions. Separately, the model
returned an inactive principal from a warm cache while a cold cache rejected
the same credential. A changed role and tenant persisted until local expiry.
These observations concern the extracted authentication function. Live HTTP
behavior across workers remains to be verified.

## Proposed decision

Resolve each protected request against the authoritative database. Remove
cross-request caching of positive and negative authentication results.
Share the result only within that request. Keep the existing transaction-local
context for downstream queries. Treat the context as data supplied by the
application. Require independent authority for protected operations.

| Option | Freshness mechanism | Operational tradeoff |
| --- | --- | --- |
| A | Query principal directly on each request | Simple, but leaves sensitive column access with the runtime |
| B | Keep worker caches and coordinate invalidation | Fewer lookups, but requires reliable delivery, race handling and outage rules |
| C | Call one restricted lookup per protected request | Adds database load and a dedicated function owner while limiting exposed fields |

## Lookup contract

Proposed signature: `ctm_authenticate_principal(text)`. Use a bound digest
parameter consistent with the existing credential lookup. Treat that input
as sensitive. Omit credentials, digests and query parameters from logs,
metrics, traces, audit payloads and errors.

Use a fresh statement snapshot on the authoritative primary. Every lookup
starting after a committed disable must reject that identity. A committed
role or tenant change must be reflected on the next such lookup. Exclude
lagging replicas and inherited snapshots that predate the change.

| Condition | Required API behavior |
| --- | --- |
| Missing, malformed, unknown or disabled credential | 401 with a uniform response |
| Exactly one active match with valid role and tenant scope | Return principal_id, name, role and tenant_id internally and evaluate endpoint permissions |
| Valid principal lacking authority | 403 without performing the protected action |
| Unavailable lookup, timeout, ambiguous identity or invalid identity state | Fail closed with a generic 503 and a sanitized internal diagnostic |

Do not silently choose one of multiple matches. Preserve the existing
role-specific rules for nullable tenant IDs. Never return the digest or
allow a caller to select an identity by submitting a principal ID alone.

## Execution and provisioning

Extend [ADR-003](ADR-003-database-role-separation-and-trusted-execution.md)
using the dedicated owner pattern of [ADR-003-A](ADR-003-A-readiness-execution.md).
Follow the [privilege design](../DATABASE-PRIVILEGE-DESIGN.md).

- Provision ctm_exec_authentication separately as NOLOGIN, NOINHERIT,
  NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS.
  Give it no memberships, service credentials or ownership of tables.
- Allow schema USAGE and column SELECT on principal_id, name, role,
  tenant_id, disabled and token_sha256 only. No writes or grant options.
  The executor owns only the reviewed lookup signature per approved schema.
- Install the SECURITY DEFINER function and its ACLs atomically. Qualify
  relations and fix search_path to pg_catalog, the trusted application
  schema and pg_temp in that order. Withdraw temporary schema CREATE
  before commit. Verify the stored path, owner, body and effective grants.
- Revoke PUBLIC execution. Among services, allow only ctm_runtime to execute
  the exact signature. Verify session_user against the approved login mapping.
  Reject ambiguous login mappings. Keep direct principal access out of the
  runtime, including through alternate views and generic registry operations.
- Inventory and replace direct principal listing, creation, disable and
  bootstrap dependencies before withdrawing legacy privileges. Use separate
  administrative authority. Keep readiness and authentication independent.

## Requests already in flight

An ordinary read authorized before a disable commits may finish. The lookup
does not cancel existing work. For sensitive writes, require a trusted
identity handoff and a fresh check within the write transaction. Follow
[ADR-002](ADR-002-usage-producer-authorization.md) for producer rights.
A separate write path must lock the principal and applicable binding and
grant revisions in a consistent order, recheck after waits and retain
locks through commit. If disable or revocation wins, reject the whole
batch. If the authorized write wins, the competing change waits.

Keep locking privileges outside the lookup executor. Review ingest-to-system
mapping, tenant/app/key consistency and router context separately. Keep
migration 0004 default deny in place pending dedicated write-path approval.

## Evidence required before rollout

1. Test fresh and upgraded schemas with real service logins. Verify exact
   results, denial of direct principal reads, restricted execution, fixed
   lookup path, failed installation recovery and repeat installation.
2. Repeat E01-E07 through HTTP with two independent workers and multiple
   replicas. Verify the first request after committed changes without a
   30-second delay. Include recovery after a denied lookup and outage.
3. Exercise both orderings of concurrent write and disable or revoke.
   Verify no partial batch, preserved attribution and no sensitive output.
4. Compare baseline and proposed builds at equal load. Record throughput,
   p50/p95/p99 latency, lookup count, pool wait, saturation and errors.
   Agree on deployment budgets before acceptance. No benchmark is claimed.
5. Verify administrative and startup flows. Drain old workers before
   declaring the freshness guarantee. If validation fails, keep protected
   routes unavailable until a verified path is restored. Never fall back
   to stale identities or broaden grants automatically.

This proposal authorizes no provisioning, migration, rollout or F-01 closure.
