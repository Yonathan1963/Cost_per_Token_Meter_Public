# ADR-001 — Usage source ownership and shared event identity

> Historical design record. What the application does today is in the [decision index](README.md).

| Field | Value |
| --- | --- |
| Date | 2026-12-18 |
| Decision | Option C accepted for F-01 at FIX-02.1B |
| Design status | Proposed implementation contract for FIX-02.1C |
| Reference | Cost per Token Meter 0.1.1 at `a87f1e4102dfae94543cdbc4207297e211520bc0` |
| Finding | [F-01](../../validation/findings/FINDINGS.md#f-01), High, open |
| Related records | [Remediation plan](../REMEDIATION-PLAN.md) · [Local regression baseline](../regression/baseline/BASELINE-REGRESSION.md) · [Historical matrix](../../validation/TEST-MATRIX.md) |

## Decision

Support two modes per usage scope and effective time. In `single_source`, one registered producer owns billing for all work in that scope. In `event_identity`, several registered producers may report the same work. Count each verified event once. Block finalization when the evidence cannot establish the billable quantity.

The choice of both modes is approved. The schema names, API changes, cutover rules and operational controls below are proposals for implementation review. This record changes no database or application behavior. F-01 remains open until integrated regression evidence supports closure.

## Why the current key cannot answer the billing question

[Gateway ingestion](../../../src/ctm/api/main.py) accepts interval totals and a source label. The [interval upsert](../../../src/ctm/seed.py) keys records by time bounds, deployment, app, API key, route tier and source. [Request rollup](../../../src/ctm/engine/rollup.py) groups individual requests into hourly rows without retaining membership in those rows. The [billing engine](../../../src/ctm/engine/billing.py) sums across sources. The [EOT and energy views](../../../db/migrations/0002_application.sql) also consume intervals.

Two sources reporting 100 tokens each can describe 100, 150 or 200 distinct tokens. Time overlap, equal quantities and matching hashes of aggregates cannot distinguish these cases. Removing source from the key can overwrite independent work. Taking the maximum loses partial overlap. A universal gateway preference can discard requests only the second producer saw. A hold prevents an unsafe charge but supplies no missing identity.

## Proposed resolution contract

### Scope and policy time

Use an exact scope of tenant, application, deployment, API key reference and route tier. A missing optional dimension is an explicit value, never a wildcard. Validate tenant ownership of application and key. Treat a disagreement about an event's scope as a conflict. Do not silently route it into two separate bills.

Apply a versioned policy by occurrence time in UTC, using half-open intervals [valid_from, valid_to). Permit at most one effective policy per scope, including concurrent edits. Record the actor, reason, revision and effective bounds. A policy gap, ambiguous match or unauthorized producer blocks the affected scope. Require a producer-supplied split at policy or attribution boundaries when aggregate totals cannot be assigned exactly. Never prorate token counts by duration.

### Resolve before aggregation

1. Authenticate the producer and map it to an authorized tenant, scope and source. Treat a submitted source label as metadata. Reserve internal rollup, workbook and simulator identities for their respective writers.
2. Persist the original observation with an immutable producer record identifier and revision. Normalize the five token classes, request count, failure status, units and occurrence time using one contract. Preserve the original evidence for review.
3. Resolve the effective policy and verify coverage. Missing expected input is distinct from a confirmed interval with zero usage. Require a recorded completion signal or equivalent reconciliation for the billing window. A clock timeout alone cannot prove completeness.
4. Apply the selected mode. Emit accepted contributions with their provenance or persist a specific unresolved reason. Keep unresolved records visible for investigation. Never silently omit them from a final bill.
5. Publish a consistent revision shared by billing, useful EOT, energy allocation, cost reporting and trace. Carry policy and input revisions through every derived result. Revalidate them inside the finalization transaction.

| Condition | single_source | event_identity |
| --- | --- | --- |
| Owner or required feed is incomplete | Hold, no automatic fallback | Hold until required coverage is established |
| Authorized secondary feed | Retain as evidence only if explicitly designated as a mirror | Accept verified distinct events from each allowed producer |
| Independent work in a mirror feed | Hold on evidence of an ownership violation. Split scope or change mode prospectively | Count distinct identities even for identical times and quantities |
| Aggregate without event membership | Allow only complete owner coverage with unambiguous interval boundaries | Hold unless a trusted manifest resolves every member and its contribution |
| Identical replay | Preserve one contribution | Preserve one contribution |
| Same identity with inconsistent content | Hold pending an explicit correction | Hold all conflicting claims pending resolution |

**Single-source limitation.** This mode relies on an accountable producer guaranteeing complete coverage. Configure it only where that guarantee can be substantiated. Require non-overlapping owner intervals within each scope and a stable replay key. Treat a different payload under the same key as a conflict. Independent streams sharing the same scope require event identity or an explicit, verifiable scope split.

**Shared identity.** Use a tenant-scoped canonical key (tenant, shared event namespace, event ID). The namespace represents the originating event authority and must be shared across reporting paths. A producer-local request ID is insufficient unless both paths map it to that authority. Preserve the current request primary key during migration. A retry of delivery reuses the event ID. Distinct billable attempts require distinct IDs under an explicit attempt policy.

For each event, compare normalized scope, occurrence time, token vector and request outcome across claims. Keep producer metadata separate. Require per-event quantities or a reference to authoritative event rows. Check each manifest for duplicate members, missing or extra events, totals by token class, request counts and failures. A list of IDs plus an aggregate total cannot establish the contribution of a partially shared event. Derived rollups retain lineage and never create additional billable events.

### Worked acceptance example

Use one tenant and scope, one successful request per event, a single token class and USD 1,000 per million tokens. A, B, C and D each contribute 50 tokens. Assume both required feeds are complete.

| Shared identity case | Gateway | Request path | Unique tokens | Expected charge |
| --- | --- | --- | ---: | ---: |
| Full overlap | A, B | A, B | 100 | USD 0.10 |
| Partial overlap | A, B | B, C | 150 | USD 0.15 |
| Independent work | A, B | C, D | 200 | USD 0.20 |
| Replay of partial case | A, B twice | B, C twice | 150 | USD 0.15 |
| Unknown membership | 100 aggregate only | B, C | Unknown | Hold |

The event sets are proposed test fixtures for the historical HA-07.1q amounts. The original aggregate-only inputs cannot prove these identities. For single-source testing, designate the gateway as complete owner of A and B and the second feed as its verified mirror. Expect USD 0.10. Remove owner coverage and expect a hold.

## Proposed data model

The names below describe logical records. FIX-02.3 must review physical keys, indexes, constraints and migration boundaries before implementation.

| Record | Purpose and required invariant |
| --- | --- |
| `usage_producer` | Bind an authenticated writer to allowed tenant scopes and producer identity. Restrict changes to authorized administrators. |
| `usage_source_policy` | Version scope, mode, owner, required feeds and mirrors. Enforce temporal exclusion with explicit null handling and exactly one owner in single-source mode. |
| `usage_observation` | Preserve immutable input revisions. Enforce uniqueness by tenant, producer, source record ID and revision. Retain the superseded reference for corrections. |
| `usage_event` and `usage_event_claim` | Store a canonical event once and link each reporting observation to its claimed contribution. Reject duplicate membership within one manifest. Preserve conflicting evidence. |
| `usage_resolution` | Record coverage, policy version, input revision, decision, reason and accepted provenance. Keep unresolved states queryable even when finalization rolls back. |
| `billable_usage_interval` | Publish verified contributions at the required time grain. A contribution appears at most once in the active revision. Preserve a link to the resolution and its lineage. |

**Shared denominators matter.** If one tenant's unresolved usage affects a deployment-hour denominator, hold every dependent allocation and invoice until that denominator is reliable. Recompute affected hours and dependent costs after corrections. Preserve measured facility energy and reconcile allocated shares. Repeated rollup or worker execution must leave quantities unchanged.

## Interfaces, migration and operations

- Retain the existing usage and request endpoints. Add producer record IDs, revisions and optional event references or manifests. Expose receipt, pending resolution and billing eligibility separately. Do not acknowledge conflicting replay as an ordinary duplicate. Return stable machine-readable reasons without exposing other tenants' evidence.
- Apply the same rules to API, workbook, simulator, worker and permitted direct SQL writes. Restrict writes to resolved records. Enforce finalization checks in the database for application roles, including direct SQL. Preserve tenant isolation and test row-level security. Store no prompt content, access tokens or raw API secrets.
- Leave migrations 0001 and 0002 intact. Use the [migration runner](../../../src/ctm/migrate.py) for forward changes. Keep the archived 0003 preview outside the migration directory. Test clean installation and populated upgrade, including rollback on migration failure and repeat execution.
- Introduce additive structures first. Inventory legacy scopes, backfill only verifiable ownership or membership and run a shadow comparison against the current path. Record unexplained differences. Never infer ownership from a source string alone. Mark incomplete legacy drafts for review and regeneration. Preserve existing finals and identify unavailable historical evidence.
- Before cutover, ensure all writers supply the required evidence or are fenced. Switch consumers to one verified revision together. Prevent older writers or finalizers from bypassing the guard. If verification fails, pause affected finalizations and retain observations for recovery. Never fall back to unchecked sums.
- Before finalization, late data or a policy correction invalidates affected drafts and derived results even if the amount rounds to the same value. After finalization, preserve the original invoice and route differences to a separately authorized adjustment with a reference to the original. The adjustment workflow requires a separate business decision.
- Index policy scope and time, canonical keys, claim membership, unresolved scopes and affected deployment-hours. Measure ingest throughput, rollup duration, finalization latency, lock waits and storage growth against a recorded baseline. Agree on capacity thresholds before rollout. Track holds by reason and age without high-cardinality customer identifiers.

## Dependencies and verification

| Finding | Integration obligation |
| --- | --- |
| F-05 | Agree on lock order before introducing new writer locks. Exercise concurrent replay, policy edits, import, aggregation and finalization. Reconcile unknown commit outcomes before retry. |
| F-02 and F-03 | Retain independent line immutability and total checks. Correct source attribution alone cannot protect finalized records. |
| F-04 | Bind draft, policy, usage, rate and allocation revisions together. Reject stale or incomplete revisions atomically. |
| F-07 and F-06 | Freeze verified event or owner lineage, policy revision, decision and quantities at finalization. Historical trace must read the frozen evidence. |

FIX-02.1D will map these cases to test IDs. FIX-02.2 must reproduce the original overcharge and preserve the independent-use control before product changes. Cover both ingestion orders, minute versus hourly inputs, boundary changes, conflicting claims, zero usage, partial failure, tenant isolation, concurrent edits, direct SQL and both tariffs. Verify exact quantities and energy shares as well as money. Re-run the existing 17 tests. Store new evidence separately and retain the original HA-07 results.

Before implementation, identify the trusted event authority for each dual-feed producer, define completion signals and decide how operators approve legacy ownership and post-final adjustments. Until those contracts exist, affected inputs remain unresolved.
