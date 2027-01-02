# Migration 0004 - Usage producer authorization

FIX-02.3D.8 | Proposed design for review | F-01 remains open

Reference commit `7f07a6d43b359e8ed9409b6f6b308b21b81c08a3`.
[ADR-002](decisions/ADR-002-usage-producer-authorization.md) selects explicit
principal, tenant and producer assignments. This proposal describes the
storage and transaction boundaries. It does not activate a writer.

## Scope and compatibility

Keep migrations 0001 through 0003 byte-identical. Add three empty tables and
their constraints, indexes, policies and guards in one transactional migration.
Preserve existing data, global request IDs, invoices and observation revisions.
Never infer grants from existing principals, labels, keys or historical traffic.

The ingest role currently enters a CTM system context. A context value alone
cannot authorize a grant. The application must authenticate the principal
and check the exact assignment before writing. [ADR-001](decisions/ADR-001-usage-source-ownership.md)
continues to govern ownership at occurrence time and billing eligibility.

## Proposed relations

### usage_producer_binding

One stable row per authorization triple. Use a positive bigint identity
binding_id as primary key. Require principal_id with the exact existing
principal key type, tenant_id text and producer_id text. Enforce uniqueness
of the triple, a foreign key to principal and a composite foreign key to
usage_producer(tenant_id, producer_id). Restrict deletion of referenced rows.
Keep identity and triple immutable. This row alone confers no authority.

### usage_producer_grant

Use (binding_id, revision) as primary key with a binding foreign key and
positive, strictly increasing bigint revisions allocated under the binding lock.
Each grant has a finite valid_from, optional finite valid_to, granted_at,
granted_by and nonblank reason. Use timestamptz and half-open UTC intervals.
Require valid_to > valid_from when present. Reject backdating at issuance.
Server-generated timestamps and authenticated actor attribution are mandatory.

Allow one controlled transition to set revoked_at, revoked_by and
revocation_reason together. Preserve the originally scheduled endpoint.
The effective end is the earlier of valid_to and revoked_at, with missing
bounds treated as open. Revocation before activation cancels the grant and
produces an empty effective range. Reject repeat revocation and edits to any
other fields. Retain the canceled revision and require a new grant for reissue.

Use a GiST exclusion constraint over the binding singleton int8range and
the effective tstzrange. Reject the maximum bigint binding ID to keep the
exclusive upper bound representable. Construct an explicit empty range for
cancellations. Follow the native range pattern of migration 0003 without
adding an extension. Test adjacent ranges and competing inserts.

### usage_observation_authorization

Append one attribution per newly persisted observation. Use observation_id
as primary key, (binding_id, revision) as a foreign key to the grant and
authorized_at as a server timestamp. Require tenant_id, producer_id and
record_id. Reference the existing usage_observation unique key
(tenant_id, producer_id, record_id, observation_id). Add a matching unique
key on usage_producer_binding(binding_id, tenant_id, producer_id) and a
composite foreign key from attribution to prevent crossed pairs.
Index the grant reference for reverse lookup. Never cascade deletes.

The controlled writer must validate the bound principal and effective revision
under lock. A foreign key alone cannot enforce time validity. Preserve the
first attribution on replay. Reauthorize every retry and record the actor
of subsequent attempts in the audit trail. A correction has its own observation
and attribution. A conflicting delivery must preserve the original and retain
conflict evidence separately. Missing attribution blocks activation for that
observation until reviewed. Legacy observations remain unchanged.

## Transaction order and authorization

1. Authenticate outside the business payload. Reject any role outside the
   endpoint allowlist. Resolve the entire batch before performing business writes.
2. At READ COMMITTED, lock all relevant principal rows in principal key order.
   Use FOR SHARE for ingestion and FOR UPDATE for grant administration and
   principal changes. Administrative creation of a first binding uses the
   same principal lock. Re-read active status and tenant restrictions after waits.
3. Lock bindings by ascending binding_id, then grant rows by binding_id and
   revision. Use shared locks for ingestion and exclusive locks for changes.
   Acquire all locks before the final authorization query. All mutation paths
   must obey the same order. Keep locks through commit.
4. In a fresh statement after locks, sample clock_timestamp() once for the
   authorization decision. Recheck principal, scope, endpoint kind, producer
   and grant at that instant. An omitted producer requires exactly one eligible
   match. Reject unknown, ambiguous or crossed assignments. Never trust a
   submitted source label. A tenant-bound principal cannot exceed that tenant.
5. Reject the whole unauthorized batch before writing observations. For valid
   new deliveries persist evidence, attribution and dependent invalidations
   atomically. Preserve a durable hold for conflicting normalized evidence.
   Authorizing ingestion never authorizes finalization.

If revocation commits first, a waiting writer must deny the delivery. If the
writer locks first and commits, the receipt retains its grant revision after
revocation. A rollback must release all locks without partial attribution.
Do not use the transaction start timestamp to decide validity after a wait.

## Privileges and activation gates

Enable and force RLS on all three tables. Revoke PUBLIC access. Stage with
default deny and no application write privileges. Explicitly review table
ownership, role membership, identity sequences and function execution rights.
The existing system context must never be sufficient for grant administration.
Separate administrative and ingestion capabilities. Block arbitrary direct
DML, including DELETE and TRUNCATE, for runtime roles. Keep audit evidence
free of credentials and raw payloads.

Before SQL implementation, verify the principal key type, disable mechanism,
existing audit hooks and test schema search path. Before activation, approve
the administrator identity, provisioning process, trusted writer privileges,
internal service identities and lock order with the downstream writers.
Confirm the consumer checks and recovery behavior in the
[implementation design](F-01-IMPLEMENTATION-DESIGN.md). No runtime switch,
automatic grants or rollback to raw summation is part of 0004.

## Required isolated checks (not run)

| ID | Scenario | Expected result |
| --- | --- | --- |
| M04-01 | Empty and populated upgrade, repeat, forced late failure | Preserve original rows, relation identities and ledger on rollback |
| M04-02 | Missing parent, crossed producer, duplicate triple | Reject inconsistent references |
| M04-03 | Adjacent, overlapping, open and canceled intervals | Admit adjacency, reject overlap, preserve cancellation history |
| M04-04 | Grant edits, repeat revocation, unauthorized direct writes | Deny changes and retain attribution |
| M04-05 | G with T1/P1 and T2/P2, crossed pairs and omitted producer | Allow only unambiguous exact assignments |
| M04-06 | Disabled or tenant-bound principal, operator, internal labels | Enforce principal and endpoint restrictions |
| M04-07 | Two sessions, both lock orders, expiration while waiting | Verify commit order with independent reader and no stale grant |
| M04-08 | Replay, correction, payload conflict and mixed unauthorized batch | Preserve provenance, durable holds and atomic rejection |
| M04-09 | Pooled connection reuse, rollback and missing context | No inherited authority or partial writes |
| M04-10 | Revoke one pair and retain another | Deny only the revoked pair and preserve historical receipts |

M04-01 through M04-04 cover schema behavior. The remaining cases require
writer integration. Keep results separate from the historical matrix and
the 124 synthetic engine tests. No test verdict is asserted here.
