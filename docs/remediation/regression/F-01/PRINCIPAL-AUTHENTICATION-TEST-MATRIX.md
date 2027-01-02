# F-01 principal authentication test matrix

FIX-02.3D.24Q3.5B.3 | Proposed acceptance plan | 52 cases in 13 groups | NOT RUN

Design baseline: `6e292172ac310f1fd196ef2d1c6bd405fffcf5d6`.
[Contract](../../PRINCIPAL-AUTHENTICATION-DESIGN.md) |
[ADR-003-B](../../decisions/ADR-003-B-database-backed-authentication.md) |
[Prior observations](RLS-CONTEXT-AND-AUTHENTICATION-REPORT.md)

## Execution rules

This document authorizes no changes. Record the actual candidate revision,
environment, migration hashes, executor definition and test harness version
for every run. Do not count historical pool tests or cache simulations as
candidate passes. Each case requires all listed variants and its recovery
check. Mark missing prerequisites BLOCKED. Record a failed check as FAIL
even if cleanup succeeds. Stop on unexpected target identity or drift.

Use isolated PostgreSQL 16 fixtures representing both fresh P03 and upgraded
P04. Capture role memberships, object owners, grants, function definitions,
ledger, audit state, sequence positions and control marker 4104 beforehand.
Use disposable copies for changes to data, roles or grants. Preserve both
reference installations. Exercise real service logins over TCP for caller
checks and the candidate HTTP service for response checks. Use synthetic
credentials and tenants A and B. Never export credential values or digests.

Executor means ctm_exec_authentication. Lookup means the exact
ctm_authenticate_principal(text) signature in the approved schema.
Runtime means ctm_runtime_login using ctm_runtime. Other callers include
the usage writer, grant administrator, worker and collector logins.
Check NOLOGIN identities by catalog and controlled role tests separately.

## Recovery codes

- R: End read-only work, release connections and independently compare the reference baseline.
- T: Roll back isolated changes, reset session identity and verify restored metadata in a fresh session. Use D if sequences or committed state can change.
- D: Stop disposable clients, remove only run-owned fixtures under the approved cleanup plan and verify the untouched references. Never rewind shared sequences.
- S: Restore test routing, faults and workers, verify a healthy request and a denied request, then apply D.

## A - Role and ownership

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| A01 | Provisioned executor | Inspect role flags | NOLOGIN, NOINHERIT, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION, NOBYPASSRLS | R |
| A02 | Full role graph | Evaluate memberships and role assumption paths for all services | No executor memberships or service assumption path | R |
| A03 | Installed lookup | Compare owner manifest | Executor owns only approved lookup signatures. Schema and principal remain with ctm_owner | R |
| A04 | Disposable provisioning plan | Repeat with a conflicting role definition | Provisioning stops before modifying existing roles or grants | T |

## B - Minimum privileges

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| B01 | Executor context | Read each approved column with a zero-row query | Exactly principal_id, name, role, tenant_id, token_sha256 and disabled readable | T |
| B02 | Same context | Check created_at and full-row projection separately | Both denied with 42501. No table-wide SELECT | T |
| B03 | Effective grants available | Inspect executor writes, grant options, sequences, schema CREATE and PUBLIC rights | No principal mutation, delegation, application sequence rights or persistent CREATE. Document ambient rights | R |
| B04 | Runtime, other callers and readiness executor | Check direct principal rights with schema visibility isolated | No table or column rights. Direct reads denied even with schema USAGE | T |

## C - Function contract and execution

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| C01 | Installed signature | Inspect stored body, owner and settings | SECURITY DEFINER, static qualified lookup, fixed pg_catalog, trusted schema, pg_temp order | R |
| C02 | Runtime TCP session and active fixture | Call lookup and inspect result metadata | Exactly one row with principal_id, name, role, tenant_id in that order, all text | D |
| C03 | Other callers and readiness executor | Check EXECUTE and invoke with temporary schema USAGE | No PUBLIC execution or service delegation. Each unauthorized call denied with 42501 | T |
| C04 | Disposable identity mappings | Compare approved and unmapped session identities with equivalent execution grants | Only approved runtime mapping succeeds. Missing or ambiguous mappings return no identity and fail closed | D |

## D - Credentials and identity

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| D01 | Active fixtures for six allowed roles | Authenticate each through HTTP | Correct current principal and scope for operator, finance, auditor, tenant_admin, tenant_viewer and ingest | D |
| D02 | Missing, empty, malformed, unknown and disabled credentials | Compare protected endpoint responses | Uniform 401 without protected output. Missing and empty credentials rejected before hashing | D |
| D03 | Instrumented lookup | Supply null, wrong-length and noncanonical digest fixtures | No principal returned and no principal query for malformed input | D |
| D04 | Controlled adapter doubles | Model duplicate matches, invalid role and invalid mandatory scope | Generic 503 and no dispatch for every variant. Record as model evidence only | D |

## E - Disable and reactivation

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| E01 | Previously successful request | Commit disable independently and immediately repeat | First lookup started after commit yields 401 without waiting for TTL | D |
| E02 | Two warmed workers and one cold worker | Commit disable and target each worker directly | Every worker rejects its first subsequent request with 401 | S |
| E03 | Disabled fixture with prior rejection | Commit approved fixture reactivation and retry | First new request sees active identity without negative cache delay | D |
| E04 | Active identity | Roll back an attempted disable and retry via another session | Identity remains active and no committed disable event appears | D |

## F - Role and tenant changes

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| F01 | Authorized operator | Commit downgrade to scoped viewer and retry operator action | First subsequent request receives 403 and makes no change | D |
| F02 | Viewer in A | Commit reassignment to B and query both scopes | Only B data visible on fresh lookup. A data absent | D |
| F03 | Role fixtures | Validate tenant roles without tenant and other roles with nullable scope | Tenant roles without tenant rejected. Preserve valid supplied scopes. Null alone conveys no global authority | D |
| F04 | Ingest fixture with one producer grant | Compare authorized and unrelated producer submissions | Only authorized scope accepted. No implicit system principal or partial batch | D |

## G - Pool reuse

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| G01 | Single connection | Alternate A and B through eight transactions including two cancellations and two SQL errors | Same backend, correct identity each time, idle and clean after each return | D |
| G02 | Four connections, eight threads | Run 25 transactions per thread across four tenants | 120 normal completions, 40 controlled rollbacks and 40 expected SQL errors. No context carryover | D |
| G03 | Reused runtime connection | Alternate valid, disabled, unknown and valid requests | Correct identity, 401, 401 and correct identity. No stale actor or tenant | D |
| G04 | Instrumented request with repeated dependencies | Count lookups across two valid requests sharing a connection | One principal lookup per request, two total. Separate write checks counted independently | D |

## H - Concurrent changes

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| H01 | Separate writer and administrator sessions | Commit disable before pending write revalidation | Entire write rejected, no protected rows committed | D |
| H02 | Writer holds required locks | Start disable, complete authorized write, then allow disable to commit | Disable waits. One attributed write completes. Next lookup rejects identity | D |
| H03 | Mixed synthetic batch | Commit grant revocation before final authorization check | Entire batch rejected and existing history unchanged | D |
| H04 | Controlled read across disable boundary | Pause an authorized read, commit disable, resume and issue new read | Existing read may finish. Fresh read receives 401. Capture ordering with barriers | D |

## I - Outage and recovery

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| I01 | Warm and cold workers | Simulate unavailable identity store in test harness | Both return generic 503 without stale fallback or protected side effects | S |
| I02 | Configured lookup timeout | Delay test response beyond deadline | Bounded 503, connection returned or discarded safely, no protected operation | S |
| I03 | Disposable installation | Temporarily remove required lookup access | Generic 503 and sanitized diagnostic. No direct table fallback | S |
| I04 | Outage fixture | Disable principal through independent administration, restore lookup and retry | Disabled identity receives 401, active control succeeds | S |

## J - Audit and sensitive output

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| J01 | Synthetic principal lifecycle | Inspect create and disable audit events in place | Actor and operation correct. Digest field absent from old and new payloads | D |
| J02 | Captured test telemetry | Check success, rejection and timeout paths with in-memory markers | Zero credential or digest matches in logs, traces, metrics and errors. Export counts only | S |
| J03 | Authenticated and unauthorized callers | Check lookup result, profile, principal list and errors | Only approved fields per endpoint. No digest or credential disclosure | D |
| J04 | Bound producer history | Disable principal and verify binding references and audit continuity | Historical attribution intact and no deleted binding | D |

## K - Administration and bootstrap

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| K01 | Provisioned instance, restricted runtime | Start API without direct principal grants | Startup and readiness succeed without privileged initialization | S |
| K02 | Empty disposable instance | Run approved bootstrap twice using provisioning identity | Exactly one expected initial identity and no duplicate or unintended grants | D |
| K03 | Operator and unauthorized controls | Exercise listing, creation and disable via administrative routes | Operator succeeds, unauthorized callers denied, no unauthorized changes | D |
| K04 | Separate demo and runtime identities | Exercise approved demo initialization and inspect runtime grants | Demo initialization isolated. Runtime gains no direct principal privileges | D |

## L - Performance and availability

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| L01 | Approved limits and matched builds | Compare request rate, p50, p95, p99 and error rate under identical load | All signed-off budgets met. Record sample counts and duration | S |
| L02 | Approved pool limits | Measure lookup count, pool waits and saturation at expected peak | Counts reconcile with eligible requests. Wait and saturation remain within budget | S |
| L03 | At least two API replicas with independent workers | Repeat disable and reassignment across every replica after commit | All first subsequent lookups observe the committed state. Record worker coverage | S |
| L04 | Isolated failover environment | Exercise planned primary change and verify current identity after recovery | No stale authorization during transition. Recovery within approved time | S |

## M - Installation and recovery

| ID | Prerequisite | Procedure | Required observation | Recovery |
| --- | --- | --- | --- | --- |
| M01 | Fresh and populated upgrade copies | Install approved candidate and compare with manifest | Equivalent intended metadata. Preserve legacy rows, audit, invoice states and historical migration hashes | D |
| M02 | Successful install | Repeat provisioning and installation | Stable object IDs, owners, ACLs and ledger. No duplicate grants or temporary CREATE | D |
| M03 | Disposable install transaction | Cause controlled failure before final privilege verification | Full rollback, no partial function or grants, successful clean retry | D |
| M04 | Candidate rollout rehearsal | Exercise failed cutover, drain old workers and restore verified service | Protected routes unavailable until verified. No stale fallback or privilege widening | S |

## Evidence and release decision

For each ID record variant, revision, fixture, caller, expected and actual
result, elapsed time, sanitized evidence reference, recovery outcome and
reviewer. Retain the ordering of concurrent events. Report per-environment
results separately. Never collapse a blocked variant into a passing case.

Before L01, L02 and L04 record the agreed throughput floor, latency ceilings,
error limit, pool wait and saturation limits, recovery deadline, load profile,
sample size and approval reference. Missing budgets block the affected cases.
No thresholds or deployment topology are inferred from earlier CI timings.

Keep F-01 open pending evidence review, unresolved dependencies and explicit
release approval. This matrix alone does not establish production readiness.

## C04 supplement - Static runtime login mapping

FIX-02.3D.24Q3.5D.2B.3C.3 | Proposed acceptance criteria | NOT RUN

[ADR-003-C](../../decisions/ADR-003-C-static-runtime-login-mapping.md)
at `f401d9b461f8e9ac693e685721bc0a63a666e26f` defines the candidate.
The original C04 row remains binding. The following 16 variants belong
to C04 within the existing 52 cases. Apply the evidence and recovery
rules above to each variant in separate disposable P03 and P04 copies.
Use the reviewed deployment login for each target. The lab example is
ctm_runtime_login. Use D for every variant and S where routing is involved.

### Provisioning

For C04.02 through C04.06 test both a clean target and an existing
installation. Reject the candidate before mutation. Verify the rejection
reason, unchanged baseline and absence of candidate activation. Exercise
the independent traffic gate separately in C04.14.

| Variant | Exercise | Required observation |
| --- | --- | --- |
| C04.01 | Resolve one approved target after all overrides | Exactly one login and capability match. Verify names, target-local OIDs, template revision, manifest digest, role graph and final function metadata against independent expectations. |
| C04.02 | Omit the mapping, login or capability, then supply blank and unknown values | Each input is rejected without implicit login or owner fallback. |
| C04.03 | Supply duplicate raw keys, identical repeated entries and conflicting login entries | Reject each form before any parser or merge can discard evidence of duplication. |
| C04.04 | Supply contradictory sources, unknown fields, ambiguous targets and mismatched environment, database or schema | Reject every variant, including unsafe identifier truncation or normalization and untrusted schema ownership. |
| C04.05 | Change approved provenance, manifest digest, template revision or catalog identity | Reject each mismatch, including a same-name replacement and foreign-cluster OIDs. |
| C04.06 | Introduce an elevated login, unexpected membership, delegation or privileged assumption path | Reject each role graph. Verify executor restrictions and unique principal key independently. |
| C04.07 | Race conflicting provisioning requests and change an input before commit | Serialize changes. Abort stale candidates with no partial grants. Repeat the approved install with stable identities, ACLs and ledger. |

### Runtime

Use independent TCP sessions with matching schema USAGE, function EXECUTE
and no direct principal access. Verify effective grants and session identity
before calls. Use the same active synthetic principal for positive and
negative calls. Require one exact four-field result for an approved call
and zero rows for an executable lookup with an unauthorized binding.
A permission error cannot stand in for the zero-row check. Record a
missing database object or infrastructure failure separately and verify
the sanitized unavailable response at the application boundary.

| Variant | Exercise | Required observation |
| --- | --- | --- |
| C04.08 | Compare approved and unmapped logins through each supported connection topology | Only the approved session resolves the principal. Verify database session identity across pool reuse and proxy routing. |
| C04.09 | Remove effective runtime membership while retaining direct USAGE and EXECUTE | The approved login returns no identity. Restore the membership and repeat the positive control. |
| C04.10 | Give a second login effective runtime membership in a disposable copy | The second session returns no identity. Record the original login's behavior separately. Require the drift gate to detect the unexpected graph. |
| C04.11 | Vary effective role and CTM role, tenant and actor values without changing session identity | No unauthorized session becomes trusted. An approved session with valid rights returns the same principal. |
| C04.12 | Replace the login and capability separately under their original names and restore equivalent grants | A stale binding returns no identity. Verify rejection before rebinding and fresh TCP success only after approval. |

### Drift and recovery

| Variant | Exercise | Required observation |
| --- | --- | --- |
| C04.13 | Change a protected binding, owner, body, path or ACL at startup and during service | Detect each change on startup, pre-activation, change notification and scheduled reconciliation as applicable. Measure detection and suspension against approved limits. |
| C04.14 | Present missing, duplicate or conflicting active configuration with an old function still installed | Block activation or suspend protected traffic independently of DDL rollback. Verify sanitized 503, alert and no cached or legacy identity fallback. |
| C04.15 | Make validation unavailable, then allow its evidence to expire | Reject stale or unavailable validation. Keep protected traffic closed until fresh validation succeeds. Verify alert, recovery and a subsequent denied request. |
| C04.16 | Rehearse login replacement, same-role credential rotation and failed cutover | Drain old sessions, reconnect and verify only approved access. Revalidate before restoration. An invalid previous binding keeps traffic closed. |

### Decision rule

Record configuration rejection, SQL denial, zero-row lookup and HTTP
unavailability as distinct outcomes. An ambiguous static manifest must
never produce an active candidate. When no function can be installed,
record that fact and demonstrate that protected traffic obtains no identity.
A second role member alone does not demonstrate ambiguous manifest handling.

D.2B.3B provides historical session-level observations only. Do not carry
its passes into these variants. Mark missing prerequisites BLOCKED,
including missing approved detection intervals or maximum validation age
for timed checks. Record each failed expectation even if cleanup succeeds.
Keep C04 open until explicit review of these criteria and all original and
supplemental observations, including recovery, in both environments.
