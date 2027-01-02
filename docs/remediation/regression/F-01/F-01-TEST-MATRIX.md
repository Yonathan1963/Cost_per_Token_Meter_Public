# F-01 regression matrix — overlapping usage

FIX-02.3A.2 · 18 December 2026 · **37 case IDs · Finding open**

[ADR-001](../../decisions/ADR-001-usage-source-ownership.md) · [F-01 register](../../../validation/findings/FINDINGS.md#f-01) · [Historical matrix](../../../validation/TEST-MATRIX.md) · [Local baseline](../baseline/BASELINE-REGRESSION.md)

Reference revision `a4bf2093c3c11aefb7cbb398416e0efb1620b9e8` includes the ADR. Its successful CI run 50402006436 covers the existing suite. The [baseline reproduction](baseline-reproduction/REPRODUCTION-REPORT.md) ran B01–B03 twice each at `3563ab8`. Four billing failures and two passing controls reproduced F-01. The other 34 IDs are acceptance cases without recorded runs. The evidence was archived at `6d39564`.

## Independent reference data

Use fresh fixtures for each variant. Within one UTC hour [10:00, 11:00) on 2026-12-01, use one tenant, app, deployment, key and tier. A, B, C and D are distinct successful requests at minutes 05, 15, 25 and 35. Each contributes 50 output tokens, zero other tokens, one request and zero failures. Use output weight 1 and USD 1,000 per million output tokens. Set all unrelated charges to zero unless specified.

Generate a gateway aggregate G and individual requests R from an independent event ledger. AB means events A and B. Use the same canonical ID for the same work across feeds. Expected usage is the sum of unique ledger contributions. Compute money in decimal arithmetic. Never derive the expected result from stored intervals, invoice lines or a digest produced by the system under test.

## FIX-02.2 — reproduce before changing production code

Run these three cases first, in both ingestion orders. Use only shipped migrations 0001 and 0002. Submit the same 100-token, two-request hourly gateway record in each case. Send R through request ingestion and hourly rollup. Run allocation, generate and finalize the token invoice. Capture raw rows by source, quantities, header, line sum and final status. Event membership in G exists only in the test ledger on this baseline.

| ID | G | R | Correct unique usage | Historical HA-07.1q charge | Expected baseline verdict |
| --- | --- | --- | --- | --- | --- |
| F01-B01 | AB | AB | 2 requests, 100 tokens, USD 0.10 | USD 0.20 | FAIL if overcharged by USD 0.10 |
| F01-B02 | AB | BC | 3 requests, 150 tokens, USD 0.15 | USD 0.20 | FAIL if overcharged by USD 0.05 |
| F01-B03 | AB | CD | 4 requests, 200 tokens, USD 0.20 | USD 0.20 | PASS if independent usage is preserved |

Record the actual verdict against the correct quantity and charge. Report reproduction separately. Reproduction requires the two specified overcharges and the passing control in both orders. A setup error, unrelated rejection or different amount requires investigation. Preserve the baseline evidence before implementation.

## FIX-02.4 — proposed acceptance contract

For event-mode cases provide trusted membership and completion evidence unless a row explicitly removes it. Reuse the B01–B03 ledgers with this additional evidence. The original aggregate-only inputs must instead follow E05. HA-07.1s established the feasibility of a hold. Its experimental error code is not required.

**HOLD** means no affected invoice reaches final status, no partial charge is published, a pre-existing draft remains recoverable and an authorized operator can identify the reason. Exercise both application and permitted direct SQL finalization. A denied SQL write alone cannot prove the application guard works. **REJECT** means the invalid operation makes no unauthorized change. For accepted cases verify the exact token vector, counts, money and lineage after commit from another connection.

### Event identity and replay

| ID | Stimulus | Required outcome |
| --- | --- | --- |
| F01-E01 | B01 with shared identities | AB once, 100 tokens, USD 0.10 |
| F01-E02 | B02 with shared identities | ABC once, 150 tokens, USD 0.15 |
| F01-E03 | B03 with distinct identities | ABCD once, 200 tokens, USD 0.20 |
| F01-E04 | Repeat both E02 submissions and rerun rollup and allocation twice | Same three events, quantities, energy and charge as E02 |
| F01-E05 | G supplies totals only, then IDs without trusted contributions | HOLD each unresolved variant, including equal totals |
| F01-E06 | Change B's amount, class, timestamp, outcome or scope under the same identity, one field per run | HOLD all affected claims, preserve both versions for review |
| F01-E07 | Duplicate, omit, substitute or add a manifest member, including equal-total substitution against a trusted ledger | REJECT invalid evidence and HOLD incomplete coverage |
| F01-E08 | Two distinct origin IDs have identical times and quantities. Replay one delivery | Two contributions, 100 tokens, USD 0.10 |
| F01-E09 | G supplies minute intervals and R rolls up hourly for E02 | Same result as E02 in either ingestion order |
| F01-E10 | Change B to 80 tokens and C to 20, keeping A at 50 | G 130, R 100, union 150, USD 0.15. Count B once |
| F01-E11 | Replay a producer record ID and revision with changed payload | HOLD conflict. No silent overwrite or discard |

### Single-source ownership and policy boundaries

| ID | Stimulus | Required outcome |
| --- | --- | --- |
| F01-S01 | G owns AB, R is a declared mirror of AB. Repeat with ownership reversed | 100 tokens, USD 0.10 in each run, mirror evidence retained |
| F01-S02 | Owner missing or incomplete, mirror present | HOLD. No fallback to mirror |
| F01-S03 | Complete owner explicitly confirms zero usage. Repeat without confirmation | Zero usage contribution when confirmed, otherwise HOLD. No requirement to finalize an empty invoice |
| F01-S04 | Mirror proves independent work C outside the owner's AB | HOLD until scope or policy is reconciled |
| F01-S05 | Replay an identical owner interval, then submit a distinct overlapping owner interval | First replay remains idempotent. HOLD unresolved overlap |
| F01-S06 | Missing policy, conflicting effective policies or unregistered producer | HOLD affected scope. Reject conflicting policy creation or unauthorized writes |
| F01-S07 | Change owner at 10:30 UTC. Submit events immediately before and exactly at the boundary, then an unsplit crossing aggregate | Old then new owner. HOLD crossing aggregate until an exact split is available |
| F01-S08 | Vary app, deployment, key and tier separately, including absent optional values | Exact policy match only. Missing dimensions never act as wildcards |

### Derived results, authorization and concurrency

| ID | Stimulus | Required outcome |
| --- | --- | --- |
| F01-X01 | E02 plus tenant T2 with 150 independent useful EOT in the same deployment-hour. Supply 12 facility kWh | Each tenant receives 6 kWh. Sum is 12 kWh. Withhold dependent finalizations if either share becomes unresolved |
| F01-X02 | X01 under three-part tariff with USD 1.00 capacity fee, USD 0.10/kWh base and USD 0.15/kWh delivered price | First tenant pays 0.15 usage + 1.00 capacity + 0.30 adjustment = USD 1.45 |
| F01-X03 | Compare E02 with a canonical one-feed ABC control. Repeat with B failed on both feeds and with nonzero values in all five token classes | Same per-class quantities, failure counts, useful EOT, costs and trace as the independently deduplicated control under the same tariff rules |
| F01-X04 | Reuse a tenant-local ID across tenants. Attempt cross-tenant read and write as restricted roles | No cross-tenant merge or disclosure. REJECT unauthorized operations |
| F01-X05 | Spoof internal rollup, workbook or simulator source labels. Exercise authorized workbook and simulator writers separately | REJECT impersonation. Authorized inputs follow their assigned policy |
| F01-X06 | Two sessions submit the same event, then conflicting variants. Synchronize before commit and reverse order | One accepted contribution on replay. HOLD conflicts. No duplicate committed contribution |
| F01-X07 | Interleave finalization with a late observation, policy change or allocation refresh in both commit orders | No mixed revision. Invalidate stale drafts. Preserve committed finals and route later changes to review |
| F01-X08 | Interrupt ingestion before completion, then restore missing evidence and retry | HOLD partial input. After recovery E02 totals appear exactly once |
| F01-X09 | Exercise permitted direct SQL writes and attempted edits of resolved contributions | Enforce ownership and eligibility at the database boundary. REJECT unauthorized edits |
| F01-X10 | Upgrade populated legacy data with unresolved drafts and existing finals. Compare fresh install, repeated migration and failed upgrade rollback | Preserve finals. HOLD unverifiable drafts. No duplicate backfill or partially applied migration |
| F01-X11 | Run both modes on token and three-part tariffs. Repeat with out-of-order delivery | Identical effective inputs yield identical quantities and amounts across delivery orders. Trace identifies the policy and accepted contributions |

### Cost, rate publication and reconciliation — FIX-02.3A.2

These four cases are **NOT RUN**. They require a metered fixture. The archived B01–B03 run recorded zero allocation rows and cannot supply energy or cost evidence. See the [implementation design](../../F-01-IMPLEMENTATION-DESIGN.md).

Use a single rack, deployment, app and tenant for one UTC hour. Establish nonzero IT energy, 12 facility kWh, USD 20 electricity, zero demand and USD 80 fixed cost for the hour. Allocate all costs to this deployment. Verify those inputs independently before evaluating results. Use the actual cost engine, time-scaled cost pool and price resolver. Do not inject a precomputed price list.

Scale A–D to 500,000 successful output tokens each. Keep output weight 1, set the input pricing weight to 0.20 and set billing.margin to 0.20. Use AB as the gateway feed. Run each event-mode row below in GR and RG order, then replay both feeds and recompute. Compare each with one complete owner reporting the union under single_source. Freeze all other parameters, including effective dates. These rates replace the B-series tariff for these tests only.

| Request feed | Unique useful EOT | USD per million EOT | Output price USD/M | Input price USD/M | Output-only invoice USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| AB | 1,000,000 | 100 | 120.000000 | 24.000000 | 120.00 |
| BC | 1,500,000 | 200/3 | 80.000000 | 16.000000 | 120.00 |
| CD | 2,000,000 | 50 | 60.000000 | 12.000000 | 120.00 |

Independent oracle: divide USD 100 by unique useful EOT in millions. Multiply the unrounded result by the class weight and 1.20. The configured factor is a markup on cost. Use decimal or rational arithmetic. Require exact token and request counts, relative tolerance 1e-9 for calculated unit costs, 0.000001 kWh absolute tolerance for energy and exact decimal equality at six places for stored rates and two for invoices. All three invoices total USD 120.00. An amount-only assertion would miss a quantity error offset by a lower unit price.

| ID | Stimulus | Required outcome |
| --- | --- | --- |
| F01-X12 | Compute rack, deployment, tool and summary results for each row and control. Recalculate after replay. Add a confirmed zero-use variant | Match counts, useful EOT and cost per million above. Reconcile USD 100 of costs and 12 kWh once at each applicable level. Zero EOT yields no unit cost or publishable rate for that deployment |
| F01-X13 | Generate and publish a fresh rate card for each row. Read committed rates independently. Generate the invoice with that card | Verify unrounded class calculations, both stored prices, output quantity, selected rate and line amount. A replay preserves rate values and row counts. Confirm no class is priced from another revision |
| F01-X14 | Seed a known card. Attempt publication with missing membership, incomplete coverage and a stale result after a policy or usage change. Include a mixed batch with a valid deployment. Exercise application and restricted SQL paths and both commit orders | Reject the affected batch atomically. From another session verify no inserts or updates and unchanged prior values. Verify a separate unaffected batch succeeds. If publication commits first, invalidate eligibility on the subsequent change. Resolve and recompute before retry. Record the blocking reason |
| F01-X15 | For each resolved row reconcile API usage and cost responses, workbook export, persisted lines, invoice trace and independent ledger over identical UTC bounds. Repeat X01 with two tenants. Remove evidence and retry | Match common dimensions, class totals, request counts, EOT, kWh, costs and amounts at each surface's precision. Require 6 kWh per tenant in X01, no cross-tenant disclosure and no finalized or authoritative partial output on hold. Label diagnostic raw exports separately |

For X14, synchronize a writer and publisher at the validation boundary. Test stale or forged result submission separately from a denied SQL operation. Capture revision IDs, card keys and before/after rows, along with hold codes. For X15 compare unformatted workbook cells using the same rounding policy. Record unavailable fields as coverage gaps. A missing mandatory comparison blocks acceptance.

## Execution and release criteria

- Use the dedicated ctm_regression instance and non-superuser runner. Confirm server identity, role, database and isolated schema before writes. Agree on cleanup for each new harness. Do not reuse the historical lab or target running services.
- Separate fixture setup errors from assertion failures. Record each variant and both orders independently. Use transaction barriers for races. A timeout without evidence of the intended interleaving is inconclusive.
- Record run ID, application and test revisions, policy and fixture versions, actual and expected quantities, monetary amounts, energy, decisions, SQL outcome and cleanup. Use PASS, FAIL, BLOCKED or NOT RUN. Exclude credentials and raw customer data. Store evidence under this directory by run ID.
- Before implementation, agree on the trusted event authority, proof of coverage, legacy approval process and handling of late adjustments. Mark dependent cases BLOCKED until their contracts are defined.
- Require all applicable acceptance variants and the original 17 tests to pass. Document dependencies on F-04 through F-07 separately. An unresolved mandatory case prevents closure. Recheck ingestion throughput, rollup duration, finalization latency, lock waits and storage growth against agreed limits before rollout. Retain the original baseline and historical verdicts.
