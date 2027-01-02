# ADR-003-D - Provenance-based configuration binding, independent identity validation and bounded resource processing

> Historical design record. What the application does today is in the [decision index](README.md).

## 1. Status and scope

**PROPOSED** for F-01. The offline implementation and its resource
criteria are documented through 4C.9. Formal adoption remains subject to
section 16. The reference commit is `1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2`.
Evidence includes local changes outside that commit. No deployment authority
is granted.

## 2. Architectural context

An observed configuration cannot define its own acceptance criteria. If the
validator derives the required consumers from the connections it sees, a
missing connection removes its own obligation. If it counts every YAML alias
as a declaration, it misclassifies reuse as a conflict. Conversely, two
different secret references can resolve to the same database login.

Maintain three separate records of what was declared, what was independently
approved and what was observed for a particular target and capture. Compare
them only after establishing their provenance.

## 3. Relationship to earlier decisions

[ADR-003](ADR-003-database-role-separation-and-trusted-execution.md) governs role separation.
[ADR-003-A](ADR-003-A-readiness-execution.md) and
[ADR-003-B](ADR-003-B-database-backed-authentication.md) govern readiness and
authentication. [ADR-003-C](ADR-003-C-static-runtime-login-mapping.md) governs
deployment-specific login mapping and drift. This proposal supplies offline
checks that support those decisions. It changes no grants, provisioning rules,
authentication functions or login mappings.

## 4. Configuration provenance

Follow the [Compose validation design](../COMPOSE-RUNTIME-VALIDATION-DESIGN.md).
Record source, document, node and location before interpolation or rendering.
Compare against an independently approved source revision and profile set.
Preserve separate declarations even when their values agree. Keep credentials,
connection strings, tokens and raw scalar values out of findings and logs.
Treat missing or ambiguous provenance as a blocker.

## 5. Immutable reference graph

Scan bounded YAML events and retain ordered nodes and explicit reference
edges. Check duplicate keys in their mapping scope, alias targets, cycles
and merge operands. Preserve the distinction between a merge and a quoted
literal key. Traverse references without recursively copying anchored trees.
Retain enough information to trace an alias back to its definition.

## 6. Declaration and consumer binding

Consolidate uses by declaration origin while preserving each consumer path.
The reference Compose input has one database URL declaration, eight structural
paths and six service candidates. Worker and simulator each have an explicit
environment alongside a service merge. Preserve both routes for review.
Those counts establish neither precedence nor an effective database login.
Reconcile the source inventory with controlled effective configuration before
drawing a deployment conclusion.

## 7. Independent service duty classification

Use the [service duty design](../COMPOSE-SERVICE-DUTY-DESIGN.md) to review
the command, entrypoint, activation and database need for each service and
CLI operation. A later argument named simulator in the seed command does
not select the simulator branch. Review API, worker, collector, migration
and seed separately. Simulator access remains unresolved. Review workbook
import, allocation and principal creation separately when invoked.

An enabled required duty needs approved paths and an identity reference.
A forbidden duty must receive no database input. An enabled unresolved duty
blocks approval. Check disabled entries for unexpected activation. Shared
implementation code conveys no authority between callers.

## 8. Expected scope and trust boundaries

Obtain the target, revision, digest, profiles, reviewed commands, replica
slots, path rules, capture and identity expectations from a protected review
process. A digest supplied alongside an untrusted document cannot establish
that trust. Validate the inventory once for the evaluation and reuse its
validated result. Match plans to the exact reviewed slots. Reject duplicates,
missing coverage and unreviewed additions. Handle a reviewed empty required
set explicitly. An empty observation alone cannot establish that case.

## 9. Identity evidence and cross-duty isolation

Follow the [runtime manifest design](../RUNTIME-LOGIN-MANIFEST-DESIGN.md).
Bind evidence to the same target, revision, inventory digest, capture, duty
and replica. Compare the resolved login with catalog names and OIDs in the
expected cluster. For every required path check session identity and current
role against the approved rule. A pooled connection cannot cover an omitted
raw leadership or lease connection. Check both where required.

Replicas of one approved duty may share its login. Distinct duties may not
share a login under this design. Compare resolved identities across duties
even when references differ. A shared origin requires resolution. Offline
consistency cannot establish capture authenticity, live membership, inherited
privileges or the absence of role assumption paths.

## 10. Deterministic decision semantics

Propagate structural and resource errors separately. For valid inputs retain
all sanitized findings, including repeats, within the limit. Use stable
reviewer-assigned references and deterministic ordering. The first applicable
code in this order determines the primary finding.

| Priority | Code | Condition |
| --- | --- | --- |
| 1 | DUTY_INVENTORY_DRIFT | Untrusted, stale or invalid inventory, mismatched pin, target, profiles, activation or reviewed command |
| 2 | UNKNOWN_DUTY | Observed consumer lacks a reviewed duty or names an unsupported duty |
| 3 | AMBIGUOUS_DUTY | More than one assignment for a consumer, including duplicate entries |
| 4 | UNEXPECTED_DATABASE_BINDING | Forbidden consumer receives database input or any consumer uses an unapproved path |
| 5 | MISSING_DATABASE_BINDING | Required enabled consumer or required binding absent |
| 6 | CROSS_DUTY_LOGIN | Verified login shared across distinct duties |
| 7 | UNRESOLVED_SOURCE | Need, origin, indirect access, target mapping or session evidence remains unresolved |

Coverage defaults to incomplete. Findings yield REJECT. Incomplete coverage
without findings yields REJECT with UNRESOLVED_SOURCE. Only complete coverage
with zero findings yields OFFLINE_PASS. No result activates a service.

## 11. Resource budgets and failure handling

The offline design requires one caller-supplied visit budget across graph construction,
binding, duty processing, scope, identity and decision. Pass it explicitly
through both graph entry points. Never reset it between files or retry a
failed phase with a fresh allowance inside the same evaluation.

| Current check | Limit |
| --- | --- |
| YAML input | 1,048,576 bytes, 50,000 events, depth 64, 1,000 aliases |
| Duty inventory | 65,536 bytes, 128 entries, 64 profiles |
| Expected replica slots and plans | 4,096 each |
| Sessions per evidence bundle | 256 |
| Findings across all producers | 4,096 |
| Actual evidence bundles | 4,096 |
| Evidence input and record including LF | 16,777,216 and 2,048 bytes respectively |
| Sessions across the input | 12,288 |
| Shared visits | 100,000 |

Visit accounting measures charged operations. It does not bound every input
allocation, scan, copy or sort. On exhaustion stop without a partial decision.
A later independent invocation must start cleanly.

## 12. Resource decisions for the offline implementation

- **K01** Check remaining visits before scanning each document. Exhaustion
  takes precedence over syntax errors in an unscanned document. This check
  consumes no visit. One remaining visit permits scanning under YAML limits.
- **K02** Reserve each finding once against a common allowance across duty,
  orchestration and identity producers. Stop at attempt 4,097 before creating
  that finding or combining results. Preserve repeated findings and the final
  defensive check. Truncation would make incomplete diagnostics look complete.
- **K03** Count supplied bundles before filtering or indexing, including
  repeated objects and unknown consumers. A cap on expected replicas alone
  left excess observations unbounded. Keep independent roster validation.
- **K04** Use the [v1 input contract](../K04-IDENTITY-EVIDENCE-INPUT-CONTRACT.md)
  at the external boundary. Charge encoded bytes before decoding and counts
  before construction. Reject known oversized input immediately. A bounded
  reader may process a prefix before detecting excess. Require a valid footer
  and EOF before dispatch. Direct tuple callers own upstream allocation.
  Multibyte framing at the byte ceiling does not relax identity field rules.
- **K05** Separate cold initialization, construction and evaluation. Compare
  outcomes, ordered findings and visits with fresh budgets. Treat timings
  and traced allocations as diagnostics, with no production latency target.

The [resource decision](../regression/F-01/K04-RESOURCE-DECISION.md) uses
scope once per bundle. At 4,096 replicas and 12,288 sessions the synthetic
wide fixture with long fields used 11,722,852 bytes in v1 versus 23,904,356
with repeated scope. The 16 MiB ceiling accommodates that v1 fixture. The
two-path model estimates 90,181 visits, leaving 9,819 for other charged
work. At 16,384 sessions the modeled margin falls to 5,723. These margins
depend on the fixture. Every limit applies independently and admission at
one boundary gives no guarantee of completing evaluation.

## 13. Alternatives considered

Source-only validation preserves locations but leaves effective overrides
unknown. Rendered-only validation can lose duplicate declarations and
reference paths. Combining both retains the evidence needed to investigate
disagreement. A final-count patch alone leaves earlier allocations exposed.
Mandatory injection into every model constructor would disrupt standalone
callers and still miss upstream parsing. Prefer explicit checks at ingress
and shared accounting throughout orchestration.

## 14. Security and operational consequences

The reviewer must maintain independent inventories and refresh evidence on
configuration, endpoint, role or profile drift. Block reuse of stale evidence
after rollback until the restored target is reviewed. Preserve diagnostic
locations without emitting sensitive values. Keep the optional validation
dependency governed by the [dependency contract](../VALIDATION-DEPENDENCY-CONTRACT.md).
Existing standalone callers need compatibility tests before error precedence
or input limits change.

## 15. Regression evidence

The historical pre-change logs cover 420 unit tests, 43 independent synthetic
trust checks and the RB01-RB18, RF01-RF20 and RS01-RS28 series.

| Observation | Interpretation |
| --- | --- |
| Visits 99,999 and 100,000 passed, attempt 100,001 stopped | The shared limit held at decision and identity sites in the tested cases |
| Scanner entered before first denial | K01 addresses work before the first charged visit |
| Two groups of 4,096 findings reached the final check as 8,192 | Overflow stopped before final sorting but after copying |
| 8,192 repeated references and 8,192 distinct bundles each used 16,437 visits and were rejected | Construction peaks differed at 65,672 and 5,833,528 traced bytes |
| 4,096 replicas with two sessions used 86,085 visits | A tested single-service fixture passed |
| 256 replicas with 256 sessions used 70,469 visits | The combined fixture passed with 65,536 sessions |

Recovery checks passed with fresh evaluations after induced failures.
These measurements remain specific to the synthetic fixtures.

The 4C.1 architecture inventory fingerprint is
`57182fdfee0f75b87dffb684ea574b66239e3f03b2ecf199f363805c67a34bfe`.
The RS28.04 evidence fingerprint is
`b1cd7f0fc245c4debb8ec230fa537cc5e13123f47979c7fb907a27079a3303a4`.

The [consolidated matrix](../regression/F-01/COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md)
records 40 passing synthetic criteria across successive revisions. Its ADR
digest identifies the original draft. The [intake report](../regression/F-01/K04-CONSOLIDATED-ACCEPTANCE-REPORT.md)
covers the current stream limits. The earlier 65,536-session fixture exceeds
the external session policy. The [measurement report](../regression/F-01/K05-MEASUREMENT-ACCEPTANCE-REPORT.md)
records eight clean samples with 28 build and 62 evaluation visits each.

## 16. Remaining acceptance and activation conditions

**D01-D18 passed offline. C04 and F-01 remain open.**
The [duty acceptance report](../regression/F-01/COMPOSE-SERVICE-DUTY-ACCEPTANCE-REPORT.md)
records the 4C.13G.1 replay. D18 passed because the unresolved simulator
blocked approval. Nine missing path proofs came from a separate synthetic
control. Live session validation remains outstanding.

Repeat regression after implementation changes. Resolve the
simulator duty and review bootstrap isolation. Reconcile controlled Compose
output with the source graph and verify actual target identities, role
membership, allowed role changes, pooled and raw sessions, drift and recovery
under the [authentication matrix](../regression/F-01/PRINCIPAL-AUTHENTICATION-TEST-MATRIX.md).
Review the resulting evidence before changing this draft's status. Deployment
requires a separate decision.
