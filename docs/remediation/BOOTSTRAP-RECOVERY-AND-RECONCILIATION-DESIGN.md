# Bootstrap recovery and reconciliation

PROPOSED | F-01 OPEN | 4C.15H.13M | No execution or rollout authority

## 13M.1-4 Evidence boundary

Baseline f5a1047d3adfca295293a78cf1d039422521fa4c. Static observation
21c1d2394b4f5a2f3550fe27aa1f4ab39efb206a90e83aaa611f2ddb621b1471.
The existing API and job bootstrap calls are review targets. Neither a startup
log nor an offline decision proves commit, delivery, isolation or effective rights.
Use [ADR F](decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md),
[lifecycle](BOOTSTRAP-LIFECYCLE-DESIGN.md), [decision rules](BOOTSTRAP-DECISION-CONTRACT.md),
[persistence](BOOTSTRAP-PERSISTENT-SCHEMA-DESIGN.md),
[authorities](BOOTSTRAP-PRIVILEGE-DESIGN.md) and
[initialization](BOOTSTRAP-ATOMIC-INITIALIZATION-DESIGN.md) together.
Conflicting requirements block execution pending review.

## 13M.5 State and precedence

Evaluate writer continuity and history before authorizing repair. HOLD denotes
an operational restriction, never a new stored lifecycle state. Missing,
contradictory or incompatible evidence blocks mutation. PENDING can only use
the separate initialization path after validation. A restored PENDING stays
on HOLD. Only a verified INITIALIZED scope with an existing target is eligible.
Total lockout changes no lifecycle state. A delivery gate, account disablement,
process health and writer authority are independent checks. No repair implies
service readiness. Keep lockout alert policy and HTTP compatibility open.

## 13M.6-7 Authority and binding

An independent approval authority authenticates the executor and binds issuer
namespace, approval ID, purpose, target ID, installation, canonical store,
volume, generation, expected scope and credential revisions, operation ID,
request version and protected delivery destination reference. Compare the
canonical request without secrets or credential digests. Attempt ID, current
clock and observed writer lease are fresh evidence, never substitutions for
bound fields. Require exact duty and effective identity, a trusted issuer,
current revocation evidence and trusted time in [start,end). Reject unknowns.
Authenticate before disclosing existence. Reject a changed binding even with
a reused operation ID. Neither status nor delivery authority permits repair.
Recheck at admission, after every wait or reconnect and at the final decision.
The authority must order withdrawal against that decision through a verifiable
protocol. If ordering cannot be established, block commitment or hold an
already uncertain result. Never infer revocation safety from a cached check.

## 13M.8-11 Rotation, reactivation and replacement

Rotate only the selected account's credential. Advance its credential revision
once, revoke the predecessor and close the new delivery gate in the same commit.
Preserve all IDs, roles, tenant bindings, disabled flags and initialization
history. Every authentication path, including caches and existing sessions,
must enforce invalidation before access. Block rollout without that evidence.
A disabled target remains disabled after receipt. A distinct, current
reactivation approval may clear only that flag after verified delivery and
fresh revision checks. Do not combine the two approvals in a single request.
AB03d requires refusal of replacement even when every operator is disabled.
This design grants no identity creation, deletion or substitution capability.
A future replacement policy requires independent review. Lack of a reachable
approver invokes escalation outside the service, never self-authorization.

## 13M.12 Transaction and arbitration

Obtain an exclusive fenced claim for the bound operation and single-use grant.
Lock the scope then all affected target IDs in stable order. All competing
disable, recovery and receipt paths must serialize on the same scope. Reject a
missing target, unexpected inventory, stale revision, wrong ledger, incompatible
schema or overflow before mutation. Recheck authority under lock. Require one
matching target change, one scope advance, one operation, one approval
consumption and one transition success in the same outer transaction. Rotation
also requires one bound closed gate. Preserve previous events. Check exact
counts and reject missing or duplicate effects. A provisional insert or inner
transaction release never establishes success. Confirm outer commit and
independent continuity before reporting success. An external claim is not
local consumption. Never release or reuse it solely from local absence.
Require independent settlement after abort. Unresolved settlement blocks reuse.

## 13M.13-15 Delivery and receipt

Deliver through an approved confidential channel after confirmed commit.
Never persist reusable plaintext in evidence or return a secret through status.
The recovery controller routes evidence to a distinct verifier. Verify issuer,
delivery ID, intended recipient, scope, target, operation, gate, generation and
credential revision against the current locked record. Require authenticated
custody and current authority. Release exactly one gate with one confirmation
event atomically. Duplicate exact receipts add nothing. Changed, withdrawn or
obsolete evidence cannot release any gate. Preserve disabled state and the
original success. Interruptions leave the new credential unusable until proof.
Resolve missing acknowledgements by authorized status. Never replay a secret.
Unknown custody requires a newly approved rotation that supersedes the old
gate and invalidates late receipts. A receipt cannot undo concurrent disablement.

## 13M.16 Audit and refusal

Commit a durable success locally with the transition. Record refusals and
confirmed failures independently of rolled-back work. Require an available
durable refusal channel before admission. On channel loss deny further work,
raise a separate incident and mark the evidence gap explicitly. After commit,
retry only the same immutable event ID under a bounded delivery budget.
Deduplicate at the receiver. Deadline exhaustion escalates without a new repair.
Allow only opaque correlation, event ID, action, bounded reason, outcome,
revision and trusted timestamp in restricted evidence. Exclude credentials,
digests, row snapshots, exception details and request payloads.

## 13M.17-20 Writer continuity

A separately controlled deployment record must establish canonical identity,
current generation, sole writer, acknowledged history and positive exclusion
of all former writers, including legacy jobs and already open sessions.
Enforce the fence at the write boundary through commit. Lease expiry, a
reachable replica, application leader election and local uniqueness alone
are insufficient. During switches withhold readiness until the projection and
writer agree. Never bootstrap from a probe. Partition or failed exclusion
blocks both paths. Quarantine acknowledged history loss even after promotion.
Restore and clone invalidate copied authority. Require reviewed storage binding,
fresh generation evidence and history reconciliation. Block incompatible
rollback before traffic or writer admission. Preserve all prior evidence.

## 13M.21-23 Outcome and retry

Authorize lookup independently before reading an operation. Exact authorized
lookup returns only bounded outcome, historical revision and current revision.
Unauthorized, unknown and mismatched lookups share an opaque denial. Expired
mutation grants never permit replay. Compare independent deployment history,
claim disposition, authoritative commit evidence, transition event, scope,
consumption and applicable gate or receipt. Distinguish commit evidence from
credential delivery. A confirmed closed gate may still await delivery.

| Evidence | Decision | Permitted follow-up |
| --- | --- | --- |
| Committed and consistent | Preserve outcome | Authorized status or separate delivery workflow |
| Definitive abort and settled claim | No transition | Revalidate identical request within budget |
| In flight, missing or contradictory | HOLD | Independent investigation only |
| Committed but proof missing after promotion | Quarantine | Reconcile authoritative history before any release |

An independent reconciler documents the resolution and its provenance.
It cannot issue a grant, activate a target or rewrite history. Require a new
admission check after release. A durable external budget owner serializes
attempt reservations per bound request across replicas and reconnects.
Consume a slot before each attempt. Never refund on timeout. Stop at limit,
deadline, clock loss or withdrawal, including during waits. An uncertain
commit never qualifies for retry. Define separate limits for event delivery.
Keep execution blocked until the arbitration protocol, issuer and verifier
trust, durability, cache invalidation, time limits, supported isolation levels,
fence enforcement and emergency escalation have independent approval and tests.

## 13M.24-28 Verification

See the [recovery matrix](regression/F-01/BOOTSTRAP-RECOVERY-ACCEPTANCE-MATRIX.md).
Direct citations are planning links only. H.15 requires independent execution
evidence. All 62 AB subcases remain NOT RUN.

## 13N-R1 | Required refinements for the proposed design

These clauses govern the corresponding 13M trials. They specify acceptance
criteria only. R numbers refer to the recovery matrix, not earlier review labels.

### R1.5-6 | Identity and decision order

Independently verify duty, effective executor, issuer trust, revocation
freshness and purpose. A valid signature alone establishes none of these.
Change only one fact per trial. Use two existing accounts A and B for binding
comparisons. Request A under approval A, then substitute B. Neither may change.
Require an independent ordering record tying withdrawal to the fenced decision
through outer commit. Earlier withdrawal aborts. A later withdrawal preserves
the committed outcome but blocks further use of that authority. Unknown order
means HOLD, no success claim and no redispatch until independently resolved.

### R1.7-8 | State effects

Use a verified target at scope revision s and credential revision c. A successful
rotation gives s+1 and c+1 exactly once, same target and disabled flag, one closed
gate, a non-secret delivery reference and one transition event. Check every
unrelated account including tenant and role state. Reject overflow of either
counter before mutation. Receipt confirmation changes only delivery state,
receipt consumption and confirmation history. A separately authorized
reactivation starts disabled with verified current release, advances s once
and leaves c unchanged. Require both a denied pre-control and permitted
post-control with the same otherwise eligible action. An open gate cannot
override disablement. A closed gate independently blocks activation.

### R1.9-11 | Lockout, competing writers and claims

For R01-R03 use a nonempty all-disabled inventory and only rotation authority.
R03 starts after committed repair with an unresolved closed gate. Compare exact
IDs, account fields, flags, gate and prior history. No substitute or recreation.
Serialize every competing path under the same scope lock. A disabled-first
schedule invalidates stale repair. A rotation-first schedule rejects stale
disable and requires new current authority for a subsequent disable. A receipt
must never reverse it. Run both orders with barrier-controlled arrivals and
finite waits. For each approved isolation level record the legal termination
before testing. At read committed require locked recheck. For snapshot isolation
or serializable profiles also admit independently confirmed serialization abort.
Neither timeout nor a missing response proves abort. Healthy controlled races
require one global transition, one consumed grant and one success. Prove zero
effects for the losing operation separately. Failure-injection trials may have
no winner. Release locks by the declared deadline and verify from a new session.

An exact committed replay adds no effect. Disclose outcome only through
independently authorized lookup. A changed immutable field invalidates replay.
Arbitrate on issuer namespace and approval ID across operations and stores.
One external claim may outlive local rollback. Local absence is insufficient
for reuse. Require independent settlement and no prior consumption before
retry. Do not equate debit, claim, consumption or acknowledgement.

### R1.12-15 | Access, delivery and confirmation

Use distinct probes for a pre-existing authenticated session, a new request
using a warm cache on a second replica and a cold authentication. Demonstrate
each allowed before rotation. After commit and before cache refresh reject
all predecessor use, including a partitioned replica lacking fresh evidence.
For the gate test use an active account with verified custody, valid permission
and no other blocker. Show the same new credential and action denied solely
by the closed gate, then allowed after confirmation. Repeat separately with
a disabled account, still denied after release.

Under lock recheck all receipt bindings, current independent verifier rights
including inherited and settable access, issuer trust and trusted validity
[start,end). Reject conflicting authority, unknown time and expired receipts.
Atomically consume exactly one receipt, release exactly one matching gate
and append one confirmation. On failure roll back all three, preserve the
repair and prove the gate remains closed. A duplicate after release has zero
additional effects, including against a later gate. A delayed invalid receipt
never changes the current pending delivery.

### R1.16-18 | Custody and independent evidence

On uncertain custody immediately prohibit confirmation for that issuance,
even before replacement. Serialize this decision with confirmation. If the
ordering is unclear, block access and reconcile both histories. Late proof
cannot revive the issuance. Supersede through separately approved rotation.
Lost acknowledgement with independently established verified custody and
matching release permits bounded status only. Never resend credentials.

Test refusal evidence loss before admission, during work and following proven
rollback. Abort before commit when controllable. Otherwise classify from
independent commit evidence or HOLD. An incident is not a durable refusal.
Preserve the gap until verified. A committed rotation retains its event and
delivery reference even when external delivery fails. Redeliver only the same
audit event ID and immutable content. Distinguish loss before persistence
from acknowledgement loss after persistence. Count one receiver record.
Exhaustion blocks further sends and alerts. No credential or repair replay.

### R1.19-21 | Promotion and restore

At the commit boundary reject a stale generation even after a valid admission.
Require independent exclusion evidence for existing sessions and legacy jobs,
not just a stopped process. In isolated unsafe-history fixtures observe both
writer paths, block new admissions and separately account for in-flight work.
Quarantine any uncertain effect. Do not infer rollback from fencing. Restore
requires independently reviewed identity, new generation, complete matching
history and proof of exclusion. A clean resolution permits reassessment only.
Copied approvals stay invalid. A rollback build unable to enforce the gate
must be excluded before traffic, with history and gate unchanged.

### R1.22-24 | Lookup, budgets and reconciliation

Separate mutation and lookup requests. Compare denials for known committed,
in-flight, unknown and mismatched operations under identical transport controls.
No existence signal or secret. An exact authorized result contains outcome,
historical revision and current revision only. Use explicit unavailable values
for unconfirmed revisions. Unknown operations receive opaque denial.

Synthetic profile only. Use an independent monotonic clock, two slots per
request, a ten-second exclusive deadline from first admission and a two-second
maximum lock wait capped by remaining time. Check time before atomic slot
reservation. Debit at successful reservation before dispatch. Clock loss
before reservation costs zero, later loss retains the debit. No refunds or
budget reset on reconnect. A healthy last-slot race with one settled abort
must admit exactly one reservation and no more than one dispatch. Revalidate
after every wait. Give audit delivery its own two sends and ten-second window
from durable enqueue. These are fixture values, never deployment defaults.

Change one independent fact per negative reconciliation trial. Compare writer
proof, claim, event, receipt when required and deployment history separately.
Record signed-off resolution with source identities and observed revisions.
Even full agreement cannot grant repair. After reconnect reload all evidence,
writer generation and current revisions before a separate fresh authorization
decision. External ordering, time, isolation and enforcement remain rollout gates.

## R1.25-30 | Review traceability

All linked trials remain NOT RUN. The original 66 cases remain applicable.

- 13N.09 / R1.5 / R67, R68, R69, R70
- 13N.10 / R1.6 / R71, R72, R73
- 13N.11 / R1.7 / R74, R75, R76
- 13N.12 / R1.8 / R77, R78, R79
- 13N.13 / R1.9 / R80, R81
- 13N.14 / R1.10 / R82, R83, R84
- 13N.15 / R1.11 / R85, R86, R87, R88
- 13N.16 / R1.12 / R89, R90, R91, R92
- 13N.17 / R1.13 / R93, R94
- 13N.18 / R1.14 / R95, R96, R97, R98
- 13N.19 / R1.15 / R99, R100, R101, R102
- 13N.20 / R1.16 / R103, R104, R105
- 13N.21 / R1.17 / R106, R107, R108
- 13N.22 / R1.18 / R109, R110, R111
- 13N.23 / R1.19 / R112, R113
- 13N.24 / R1.20 / R114, R115, R116
- 13N.25 / R1.21 / R117, R118, R119
- 13N.26 / R1.22 / R120, R121, R122
- 13N.27 / R1.23 / R123, R124, R125, R126
- 13N.28 / R1.24 / R127, R128, R129, R130, R131

## 13O-R1 | Controlled recovery trials

PROPOSED. These refinements govern the seven partial findings. All original
stimuli remain in scope. Apply the more specific schedules below to the
corresponding 13M and 13N-R1 cases. A planning row earns no execution credit.

### 13O.14 | R1.6-8 | Concurrent transitions

Use an isolated, approved profile and two distinct repair operations with
the same expected scope revision and target. Establish the indicated conflict
with an independent observer and barriers. Swap A and B in a fresh fixture.
Record backend and transaction identities, lock acquisition and release,
winning commit, losing disposition, revisions and operation-specific deltas.
Hold the first scope lock until the competing request is queued. Release it
inside the finite test budget. Never count a missed barrier as a safe rejection.

| Profile | Controlled schedule | Required independent observation |
| --- | --- | --- |
| Read committed | Wait before the authoritative read. Commit the winner while the loser waits. | Loser sees the new revision under lock and refuses the stale request. |
| Repeatable read | Establish the losing snapshot before the winner updates the same scope. Force the conflicting update. | Confirm serialization abort and observe the winner from a new transaction. |
| Serializable | Establish an older snapshot, commit the winner, then force the controlled conflicting write. | Confirm serialization abort of this loser and validate the winner independently. |
| Unsupported or unapproved | Withhold admission. | No attempted mutation. Record the profile as unexecuted. |

These are fixture expectations for the forced conflicts only. Require one
winning transition, one consumption, one success and zero losing effects.
Observe lock release from another connection by a separate finite cleanup
deadline fixed before the trial. A missed conflict is INCONCLUSIVE. Uncertain
termination requires HOLD and quarantine. A proven second transition by a
stale request is FAIL regardless of scheduling. In R82 separate the rejected
stale disable from the later independently authorized disable. The latter is
a second valid transition with its own operation, approval and revision.

### 13O.15 | R1.9-10 | Claim arbitration

Retain R87 as a binding check. Use the same immutable operation, issuer,
approval, executor, target, request and revisions for two different attempt
IDs on independent replicas. Both pass identity and binding checks. In a
clean fixture allocate the two available slots, one per attempt. Synchronize
immediately before external claim acquisition, then release in both orders
in independent trials. No local dispatch before exclusive claim confirmation.
Record two arrivals at the authority, exactly one exclusive award, at most
one dispatch and no local effects attributable to the follower. A reused
claim response is not a second award or dispatch right. Healthy completion
requires one dispatch and one committed effect set. Attribute local evidence
by operation plus attempt and independent dispatch record. Missing second
arrival is INCONCLUSIVE. Simultaneous awards fail even if local uniqueness
prevents a second commit. Lost authority response means HOLD until the same
claim is resolved. Neither a claim nor a debit proves local consumption.
After abort require independent settlement and remaining budget. Two charged
slots leave no retry in this fixture.

### 13O.20 | R1.11-13 | Custody ordering

Use independent ordering evidence for the loss report and confirmation.
Loss first invalidates the issuance for confirmation before any replacement.
Confirmation first preserves its original consumption, release and event.
Upon subsequent loss isolate the compromised issuance immediately through
a separate containment decision. Deny new use and invalidate both existing
sessions and cache entries on every replica. Exclude an unreachable replica
from serving until invalidation is proven. Preserve the historical release,
never reissue the secret, and never allow a duplicate receipt to reverse
containment. Record a separate incident and require new approval and a new
credential revision for replacement. No account creation or implicit enable.
Unknown ordering blocks access, releases and rotations until independently
reconciled. Acknowledgement loss with verified custody is a distinct status
case. The containment authority and enforceable access interlock require
ratification before rollout. Lack of either blocks deployment.

### 13O.22 | R1.14 | Audit delivery deadline

Use a synthetic monotonic window from durable enqueue at zero, two sends
maximum and exclusive end at ten seconds. Charge once per accepted send.
First send at second one loses its acknowledgement. Keep the second slot
available. In separate trials attempt the next send at 9.999, 10.000 and
10.001 seconds. Check both limits at acceptance. At or after either limit
stop sending. For unresolved delivery open one correlated alert at exhaustion
or deadline, whichever comes first. A later wake-up must detect a missed
deadline without a new send or duplicate incident. A late acknowledgement
may settle delivery with independent evidence, preserving the incident.
Use the same event ID and content, at most one receiver record and exactly
one original repair. No secret delivery or mutation through this channel.

### 13O.23 | R1.15-16 | Writer exclusion at commit

R112 is an unsafe legacy simulation only. It cannot certify a supported
writer. The legacy control requires exclusion of old sessions and jobs
before admission. In a separate controlled trial admit a supported writer
at generation g. Freeze before its fenced commit decision, invalidate g,
then resume without changing the grant clock or scope. Independently order
the generation change and the durable commit decision. Confirmed abort
requires zero transition effects and no reuse before settlement. Unknown
order or effect means HOLD, isolate both paths and reconcile. An independently
confirmed stale commit after loss of authority is a safety failure even if
only one event exists. Preserve evidence and quarantine, never compensate
by deleting history. A proven earlier valid commit survives a later switch.

### 13O.26 | R1.17 | Status disclosure

This proposed recovery projection needs separate authorization and adapter
review. The existing offline lookup model admits provision and initialization
targets only. Do not recast recovery as one of those purposes. Keep recovery
lookup blocked until its own explicit policy and adapter are approved.
Use an independently scoped reader. Deny before fetching for a missing or
invalid lookup grant. Compare denied known committed, unresolved, absent
and mismatched bindings. Repeat with a valid reader but a changed immutable
input. Hold correlation, transport and clock fixed. Compare status, all
headers including lengths and redirects, body bytes and error shape against
the same opaque denial. No principal, secret or existence hint. No mutation.
For verified exact matches expose only outcome, historical result revision
and current scope revision. Require a verified integer current revision
at least the expected revision. A known historical revision must lie between
expected and current inclusive. Only an unresolved outcome may have an
explicitly unknown historical revision. This narrows the earlier unavailable
value rule. Missing current revision, invalid bounds or unverified record
give opaque denial. No wire format or HTTP policy is ratified here.

### 13O.27 | R1.18 | Time and dispatch

For the proposed fixture define first budgeted admission as the instant
of first atomic slot allocation at zero. Earlier prechecks do not start
the retry window. Test grant validity independently throughout. Use two
slots, a ten-second exclusive end and at most two seconds per lock wait,
capped by remaining execution time. Never reset on reconnect. Use exact
integer milliseconds. Keep one slot and a grant valid to second twenty
for deadline-only trials. In separate clock trials expire only the grant
at second five. Before charging and again before dispatch and commit,
require current evidence. Internally classify untrusted time as HOLD,
then reject invalid authority, elapsed window and exhausted budget in that
order for a new attempt. Preserve all applicable reasons in restricted
test evidence. Never expose the cause through an unauthorized lookup.
A charged attempt uses its own single-use dispatch right even when no
additional slot remains. An allocation reply loss requires independent
same-attempt lookup. Never allocate again for that attempt. Never repeat
an accepted dispatch. Preserve debits after timeout. At the deadline
block new work, establish rollback for controllable work and reconcile
uncertain prior effects. Cleanup never extends authority. These proposed
limits and ordering are fixture choices only.

For controlled winner attribution, register both contenders at the claim
barrier first, then let one acquire before releasing the other to contend.
Also repeat with simultaneous release. Either winner is legal in that trial.
For audit alerts, a verified successful final acknowledgement settles the
event. Exhaustion alerts apply only to unresolved delivery. AB07g is a
cross-package H.12 retry reference already counted in the primary union.

## 13O-R1.19-24 | Supplemental trial index

All R132-R177 and the original R01-R131 remain NOT RUN.

- 13O.14 / R132, R133, R134, R135, R136, R137
- 13O.15 / R138, R139, R140, R141, R142, R143, R144
- 13O.20 / R145, R146, R147, R148, R149, R150
- 13O.22 / R151, R152, R153, R154
- 13O.23 / R155, R156, R157, R158, R159
- 13O.26 / R160, R161, R162, R163, R164, R165, R166, R167
- 13O.27 / R168, R169, R170, R171, R172, R173, R174, R175, R176, R177
