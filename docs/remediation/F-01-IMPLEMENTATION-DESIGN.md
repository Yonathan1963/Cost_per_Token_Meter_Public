# F-01 implementation design — one billing basis across consumers

FIX-02.3A · 18 December 2026 · Proposed for review · No migration applied

Reference commit `6d39564aed3f66d49e2699fc2cfea7d69eaab690` · [ADR-001](decisions/ADR-001-usage-source-ownership.md) · [37-case matrix](regression/F-01/F-01-TEST-MATRIX.md) · [Baseline evidence](regression/F-01/baseline-reproduction/REPRODUCTION-REPORT.md)

## Objective and limits

For each billing window, count verified work once and preserve legitimate independent work. Every authoritative result must identify the same applicable source decisions. An unresolved input can affect a second tenant through a shared deployment-hour. Block dependent results and keep unrelated work available.

The baseline reproduced excess charges in both ingestion orders. It used direct handlers and rollback, with no energy rows. The cost and rate risks below follow from the code. X12–X15 must establish their behavior experimentally. Option C is accepted. The physical schema, locking protocol and rollout below require review before implementation.

## 1. Data flow and invariants

1. Authenticate a producer and validate the scope against tenant, app, deployment, key reference and route tier. Normalize timestamps to UTC and record the original precision. Use half-open windows. Null dimensions match only null. Reject spoofed internal identities.
2. Store immutable evidence before reducing it to hourly values. A receipt records ingestion only. Validate class counts, outcome, membership and completeness. Never infer identity from equal quantities.
3. Resolve one effective policy at occurrence time. Store both accepted decisions and holds. Produce one immutable resolution revision per affected scope and window. Invalidate downstream revisions in the same transaction as any material change.
4. Calculate EOT, energy and costs from accepted contributions. Promote a coherent revision only after all dependent calculations succeed. Never combine current membership with a previous energy denominator.
5. Check every required scope and revision again before publication and finalization. A missing decision is unresolved. A confirmed zero is a valid observation. An empty set of returned rows cannot prove coverage.

### Proposed storage contract

Use additive PostgreSQL 16 objects in a new forward migration. Preserve migrations 0001 and 0002, the archived lab preview, historical intervals and final invoices. Keep the existing request primary key. Do not copy the archived migration into production.

| Logical object | Keys and enforcement |
| --- | --- |
| usage_producer and usage_scope | Bind credentials to trusted producers and permitted scopes. Use a surrogate scope ID with a tenant-inclusive UNIQUE NULLS NOT DISTINCT natural key. Validate app and key relationships |
| usage_source_policy and policy_feed | Store scope, mode, owner, required feeds, mirrors, validity, revision and actor. Serialize policy changes on the parent scope before checking overlap. Require exactly one complete owner in single_source. Reject crossing aggregates without exact splits |
| usage_observation | Unique tenant, producer, record ID and revision. Replays compare normalized payloads. Keep conflicting evidence separately without overwriting the first claim. Explicit corrections link to the superseded observation |
| usage_event and usage_event_claim | Unique tenant, origin namespace and event ID. Preserve per-observation membership, quantities and outcomes. Compare claims across scopes before acceptance. Keep accepted and conflicting claims distinguishable |
| coverage and usage_resolution | Record required producer windows, completion evidence, dependency revisions, status, reason and provenance. Expected windows must exist independently of received data. Reject missing windows on read |
| billable_usage_interval and lineage | Store accepted contributions grouped by resolution revision, scope and exact time slice. Link each event once per active revision or reference one eligible owner interval. Retain all five classes, requests and failures |
| calculation basis and output references | Map each allocation, costing run, draft and published rate batch to its exact input revisions, effective prices and weights. Track whether a revision remains eligible. Preserve historical references on invalidation |

Index scope/time, producer replay keys, event identity, unresolved windows, active deployment-hours and reverse dependencies from revisions to derived outputs. Restrict base writes to the approved writer functions. Apply tenant policies to every new tenant-bearing table and use security-invoker views. Verify privileges under the actual application roles. Global allocation must compute shared denominators without exposing other tenants' rows.

## 2. Resolution and coverage

**Single source.** Accept non-overlapping owner contributions when the owner certifies complete coverage. Preserve mirrors only as supporting evidence. Hold a missing owner, an overlap with inconsistent bounds or demonstrated independent work outside ownership. A delivery replay with unchanged content contributes once.

**Event identity.** Map producer-local IDs through the shared origin authority. Require a complete manifest or trusted per-event rows. Check membership and every class total against the aggregate. Deduplicate identical claims before hourly grouping. Distinct attempts follow the approved attempt policy. Hold incompatible outcomes, scopes or token vectors. A rollup is a derivative and never an additional event.

**Time and failures.** Split at hour, contractually relevant policy and weight boundaries only when exact evidence exists. Use distinct event outcomes for useful EOT where available. For aggregate-only owners, document and gate the existing proportional failure estimate until the business approves its use. Preserve raw counts separately from useful EOT. Do not silently change which token classes or failed work the tariff bills.

Proposed reason codes include POLICY_GAP, OWNER_INCOMPLETE, MISSING_MEMBERSHIP, EVENT_CONFLICT, AMBIGUOUS_INTERVAL, STALE_ALLOCATION and STALE_PRICE_BASIS. Store reasons with the resolution or derive them from durable state. An exception that rolls back finalization must not erase the only evidence of a hold.

## 3. Consumer contract

| Proposed view | Grain and content |
| --- | --- |
| v_usage_resolution_status | Expected scope/window, current revision, coverage, eligibility and reason. Include missing evidence and blocked dependencies |
| v_billable_usage | Verified scope/time slice, revision, accepted token vector, requests, failures and lineage reference |
| v_billable_usage_eot | Same grain plus effective weights, EOT and useful EOT |
| v_billable_usage_energy | Accepted slice and deployment-hour allocation at matching revisions, with attributed facility kWh |

Views expose data. A separate eligibility check must cover the entire requested window, including rows omitted from accepted-only views. The finalization and publication guards must enforce it inside the write transaction.

| Component | Required change | Checks |
| --- | --- | --- |
| API ingestion, seed and workbook import | Persist trusted producer identity and coverage. Preserve the existing payload shape where sufficient. Mark unsupported legacy input pending and reserve internal source labels | E05–E08, S01–S08, X04–X05 |
| rollup.py and worker.py | Preserve event membership before grouping. Write a new revision on effective change only. A successful rollup with failed allocation leaves the hour ineligible | E01–E11, X06–X08 |
| allocation.py | Replace raw v_usage_eot in the deployment-hour denominator. Recompute all affected racks and tenants. Retain measured energy separately and expose unallocated energy for zero useful EOT | X01, X03, X12 |
| costing.py | Read revision-matched deployment_energy and v_billable_usage_energy. Reconcile rack, deployment, tool and summary results before preparing prices | X12–X14 |
| billing.py | Replace both raw usage reads and the raw trace deployment filter. Rate accepted class quantities, use matching energy shares and bind the draft to its basis | E01–E05, X02, X07, X15 |
| API results and workbook export | Replace raw interval counts, EOT and energy reads in authoritative outputs. Mark raw diagnostics separately. Preserve tenant filters and common UTC bounds | X04, X15 |
| Legacy request views, quality and parameters | Inventory downstream consumers of v_request_eot, v_request_energy and v_tenant_app_monthly. Keep request diagnostics separate. Retain meter quality checks. Record resolved parameter versions | X03, X15 and baseline suite |

### Cost and publication rules

At one million useful EOT, USD 100 of total cost yields USD 100 per million EOT. Counting two million halves the apparent unit cost. With an output weight of 1 and a cost markup of 0.20, the corresponding output prices are USD 120 and USD 60. The invoice amount can remain unchanged. Assert both quantities and rates.

Preserve fixed-cost allocation by GPU hours with the existing IT-energy fallback. Preserve energy prices and demand allocation by measured shares. Divide full cost by verified useful EOT and multiply by one million. Use the effective class weight and configured markup. Compare unrounded calculations against a decimal oracle. Round once to six places for storage and apply the existing invoice rounding rule. A zero denominator yields an undefined unit cost and no rate publication.

The current publish_rate_card accepts a computed dictionary and upserts rows. Replace trust in caller-supplied values with a server-owned calculation ID. Resolve the persisted batch, recheck every input revision under lock, validate its exact deployment/class key set and write all rates atomically. Reject the entire affected batch before any upsert on missing, stale or blocked inputs. Previously published rows stay auditable. Block new dependent billing against a superseded basis until recomputation. Keep fixed contractual rates distinct from derived rates. Restrict direct table writes and enforce equivalent checks on every permitted SQL path.

## 4. Transactions and recovery

Proposed lock order for review with F-05: acquire the existing audit lock first on transactions that will require it, then affected scope IDs, canonical event identities, shared deployment-hours and finally output rows, in stable order within each group. Include implicit trigger acquisition, importer, policy edits, meter updates, rate publication and finalization. Re-evaluate the affected set after locking. Restart if it expands outside the locked set. Do not ship new locks until the real writer order has been tested. Measure global audit contention explicitly.

Run heavy work against recorded inputs outside the short publication transaction. Under lock verify coverage and compare revisions again. If a writer wins, reject stale output. If publication wins, the later writer invalidates dependent eligibility without rewriting issued invoices. Retry only a confirmed rollback in a fresh transaction within bounded limits. Reconcile an unknown commit outcome by operation ID before any replay. Test both commit orders with barriers and a separate reader.

## 5. Delivery and release gates

1. **FIX-02.3B** — Prepare additive migration 0003 and migration tests. Exercise clean installation, populated upgrades, repeat execution and failed upgrade rollback. Keep new reads disabled during compatibility work.
2. **FIX-02.3C** — Implement replay, conflict, coverage and resolution rules with synthetic source fixtures. Preserve the independent B03 control. Use E05 for insufficient legacy evidence.
3. **FIX-02.3D–F** — Connect billing, allocation, costing, publication, API and workbook paths behind a common eligibility check. Keep old writers fenced during activation. Compare shadow results before switching all dependent readers together.
4. **FIX-02.3G** — Classify legacy scopes using verified ownership or membership. Hold unresolved drafts for review. Keep final invoices intact. Coordinate historical evidence with F-06/F-07 and the draft revision check with F-04.
5. **FIX-02.4** — Run the 34 acceptance IDs and required variants, preserve B01–B03 as historical evidence and rerun the original 17 tests. Record results separately. Measure latency, throughput, lock waits and storage growth. Require an agreed threshold and disposition for each gap before rollout.

If rollout fails, pause affected publication and finalization, retain evidence and restore service only on a verified basis. Never silently resume raw summation. No automatic rollback of historical data is proposed.

### Decisions still required

Before activating a production scope, identify its event authority, completion signal, billable attempt policy and legacy approver. Confirm treatment of failed aggregate usage, effective weight boundaries and post-final adjustments. For the migration review, resolve extension availability, role grants and lock-order feasibility. Use synthetic policies for isolated development until those decisions are recorded. No production migration, deployment or closure is authorized by this design.
