# ADR-002 - Principal, tenant and producer authorization for usage ingestion

> Historical design record. What the application does today is in the [decision index](README.md).

| Field | Value |
| --- | --- |
| Date | 2026-12-19 |
| Decision | Option C accepted at FIX-02.3D.6 |
| Status | Mapping model accepted. Implementation contract proposed for review. |
| Reference | Cost per Token Meter 0.1.1 at `5d0c2a8662dc3a80104c9333ecfba0aac9836549` |
| Finding | [F-01](../../validation/findings/FINDINGS.md#f-01) remains open |
| Related | [ADR-001](ADR-001-usage-source-ownership.md), [implementation design](../F-01-IMPLEMENTATION-DESIGN.md), [engine report](../regression/F-01/ENGINE-RESOLUTION-REPORT.md) |

## Decision

Use an explicit authorization table. A principal has no producer access until an authorized administrator grants a specific tenant and producer pair. A dedicated client can hold one grant. A central gateway can hold several independent grants. Adding a producer or tenant creates no implicit permission.

For example, granting gateway G access to (T1, P1) and (T2, P2) leaves (T1, P2) and (T2, P1) unauthorized, even if those producers exist. Removing the first grant leaves the second intact.

| Option | Trade-off |
| --- | --- |
| A. One principal per tenant and producer | Simple isolation, more credentials and rotation work for shared gateways |
| B. Multiple explicit permissions per principal | Supports shared gateways while leaving storage and revocation mechanisms unspecified |
| C. Explicit mapping table per principal and pair | Shared enforcement and auditable changes, with additional administration and transactional checks |

## Evidence from FIX-02.3D.1 through FIX-02.3D.5

These are static observations at the reference commit. No cross-tenant access was demonstrated.

- [Authentication](../../../src/ctm/api/auth.py) allows ingest and operator roles at the ingestion endpoints. Principal.tx maps ingest to the global CTM system context. [db.tx](../../../src/ctm/db.py) sets transaction-local role, tenant and actor values.
- [Key resolution and ingestion](../../../src/ctm/api/main.py) use a batched lookup and setdefault. Supplied tenant and app values survive that operation. The interval path accepts a source label. Both responses report input counts.
- [Interval upserts](../../../src/ctm/seed.py) replace quantities. Request inserts skip duplicate global request IDs. Neither SQL operation alone establishes equivalent replay.
- [Rollup](../../../src/ctm/engine/rollup.py) and [workbook import](../../../src/ctm/workbook/io.py) rebuild selected intervals. [Worker jobs](../../../src/ctm/worker.py) have separate transactions and exception handling.
- [Migration 0003](../../../db/migrations/0003_usage_source_ownership.sql) registers producers by tenant and producer ID. Its registry insert policies require the CTM system context. That context alone cannot identify the external producer.

## Proposed enforcement contract

### Grants and lifecycle

Use a proposed `usage_producer_grant` table with a principal foreign key and a composite foreign key to `usage_producer(tenant_id, producer_id)`. Require all three IDs. Keep grant identity, revision, effective UTC bounds, granting actor, reason and revocation attribution. Prevent overlapping effective grants for the same triple. Keep historical rows and link receipts to the authorizing grant revision.

Only an authorized administrative path may issue or revoke grants. Ingestion cannot grant itself access. Record changes in the audit trail without credentials or raw payloads. Apply least privilege and forced row-level security. Review SQL privileges and application context together.

Use server time for authorization at ingestion. Check the current principal, role, tenant restriction and active grant in the write transaction. A tenant-bound principal cannot exceed that tenant. A principal without a tenant still needs an exact grant for every pair. Serialize grant changes with affected writes in deterministic order. A revocation that commits first must block the write. A committed receipt retains its historical attribution after revocation.

### Request processing

1. Obtain the principal from authentication. Ignore client assertions of actor or database role. Keep endpoint role checks and require grant checks for operators too.
2. Resolve key, app and tenant from trusted registry rows. Compare every supplied dimension with the resolved values. Reject mismatches and unknown keys. Where keys are optional, require an unambiguous authorized tenant and app. Match deployment, key and route tier against the exact scope. Nulls never act as wildcards.
3. Treat a submitted producer ID as a selector. Resolve it within the authorized tenant and permitted endpoint kind. If omitted, allow inference only for one eligible match. Reject missing or ambiguous authorization without revealing other tenants' identities.
4. Derive source kind from the registry. Reserve request_rollup, workbook and simulator for controlled internal writers. A source label never grants authority. Bind internal writers to explicit identities and applicable grants. Derived rollups retain original lineage.
5. Prevalidate every record before business writes. Reject a mixed unauthorized batch atomically. Use a controlled writer with the minimum required privileges. Never expose a general system transaction to request-controlled SQL. Retain the authenticated actor throughout.
6. Apply [ADR-001](ADR-001-usage-source-ownership.md) separately at occurrence time. Authorized evidence with a missing billing policy remains unresolved. A grant alone confers no ownership, coverage, pricing or invoicing eligibility.

### Evidence and compatibility

Preserve immutable observations keyed by tenant, producer, record ID and revision. Identical replay contributes once. Retain contradictory normalized evidence and a durable hold without overwriting the original. Link corrections explicitly. Make conflict evidence durable before returning a conflict response. Never allow an exception to erase the only evidence.

Distinguish receipt, replay, conflict, pending resolution and billing eligibility in the API contract. Preserve existing endpoint shapes where safe. Define response compatibility before changing the meaning of accepted. Keep the existing request primary key and shadow references during transition. A legacy key collision must never silently discard independent evidence.

Invalidate affected downstream eligibility atomically with material changes. A successful rollup followed by failed allocation must leave dependent results blocked. Require matching revisions at publication and invoice finalization. Preserve issued invoices and route adjustments to separate review.

## Verification and rollout gates

- In isolated PostgreSQL tests, exercise dedicated and shared principals, crossed pairs, missing grants, disabled principals, expired grants, ambiguous selection and both revocation commit orders.
- Verify key and scope mismatches, reserved labels, mixed batches, operator behavior, direct SQL restrictions, audit attribution and transaction-context cleanup after connection reuse.
- Exercise both ingestion paths, workbook, simulator and worker. Verify replay, durable conflicts, rollback, late corrections and stale downstream results. Compare shadow output with the historical controls and the [F-01 matrix](../regression/F-01/F-01-TEST-MATRIX.md).
- Review the grant administrator, identity provisioning, initial grant inventory, response compatibility and deployment sequence before activation. Never infer grants from historical source strings. Keep unsupported historical input unresolved.
- Preserve migrations 0001 through 0003. Prepare any new schema in a separately reviewed additive migration starting at 0004. Fence incompatible writers before switching consumers. On failure suspend affected publication and finalization.

This decision records design intent only. It creates no grants, changes no historical verdicts and authorizes no migration, deployment or closure of F-01.
