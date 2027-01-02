# Atomic bootstrap initialization and idempotency

PROPOSED | F-01 OPEN | 4C.15H.12O-R1 | Documentation only

Source commit `a9ab767befbbe2e4bce1f35b484fd7c4c4868031`  
12L observation `5eeee976304082757423c0cbc7bede30e1a3b64ea7da5e923c6b2aebef29add4`

## 12M.1-5 | Evidence and scope

The [lifecycle design](BOOTSTRAP-LIFECYCLE-DESIGN.md), [decision contract](BOOTSTRAP-DECISION-CONTRACT.md),
[persistent schema proposal](BOOTSTRAP-PERSISTENT-SCHEMA-DESIGN.md) and
[privilege boundaries](BOOTSTRAP-PRIVILEGE-DESIGN.md) constrain this proposal.
The [transaction matrix](regression/F-01/BOOTSTRAP-ATOMIC-INITIALIZATION-ACCEPTANCE-MATRIX.md) defines future observations.

The 12L source inventory found three calls to seed.bootstrap in api/main.py:44
and cli.py:71,76. The administrative call at cli.py:112 is a distinct path.
The lifespan handler logs exceptions and reaches yield. A running process
cannot certify creation. The db.py:45-50 context yields inside a transaction.
The log at seed.py:88 precedes the caller's confirmed commit. Migration at
migrate.py:62 uses its own transaction boundary. Neither log establishes durability.

In migration 0002 the principal ID has a primary-key marker and the token
digest has unique and non-null markers. Migration 0004 references principal ID.
The conflict clause at seed.py:78 targets ID only. A skipped insert could
leave a disabled row unchanged. A different ID can still collide on digest.
Treat either as a failed new creation. Never update, reactivate or rotate
an existing account as compensation. Check actual constraints, audit trigger
attachments, isolation and effective rights independently before integration.
These observations describe source text, with no catalog or concurrency proof.

## 12M.6-9 | Entry and request identity

Only a separately authenticated initializer may request this transition.
Require independent evidence of executor, effective duty, trusted issuer,
purpose, approval namespace and ID, operation ID, expected revision, canonical
store, installation, original volume, generation, current writer and fence.
Verify fresh scope provenance, compatible ledger and state version, trusted
time within the inclusive start and exclusive end, revocation ordering,
unused grant and coherent history. Fail closed on missing or ambiguous facts.
A provisioning grant, readiness result or CHECK_TRANSACTION alone conveys
no write authority. Keep API startup, seed, migration and administration
outside the initializer. Fence legacy paths before enabling any new writer.

Use the installation and operation ID as the local operation key. Bind the
immutable request fields defined in R1.7 plus target ID, approved operator role and
an immutable credential issuance reference. Reject ambiguous encodings,
unrecognized fields or mutable aliases. The reference must identify one
immutable issuance without exposing credential material. No secrets or
credential digests in operation metadata, logs, receipts or responses.
Bind approval consumption independently by issuer namespace and approval ID.
An external decision must prevent use across copied stores. Its protocol
and canonical encoding require approval before implementation.

Only a verified fresh PENDING marker at the exact authorized revision can
advance. Require no conflicting account or prior initialization history.
A missing marker, disabled-only inventory, empty restored store, contradictory
receipt or unresolved earlier operation cannot establish freshness. Hold
ambiguous histories for reconciliation. Never reset INITIALIZED after account
loss. Adoption and recovery are separate operations.

## 12M.10-15 | One local commit

1. Authenticate and authorize before revealing operation state. Obtain an
   independently fenced writer decision for this installation. Establish one
   outer local transaction on the authoritative writer with bounded waits.
   A nested savepoint release cannot confirm the outer commit.
2. Serialize all eligibility changes at the same installation boundary.
   Lock scope first, then affected targets in stable canonical ID order.
   Include administrative creation and disablement. A missing target has no
   existing row to lock. Require shared serialization and uniqueness checks
   for absent targets. Reject any path that can bypass the boundary.
3. After each wait, re-read authoritative scope, operation, consumption,
   target inventory and revision. Classify replay before applying new-write
   predicates. Revalidate authorization, time, ledger, generation and fencing
   immediately before mutation. Reject effective withdrawal. If ordering
   through commit cannot be proved, withhold success and reconcile.
4. For a new operation record the bound operation and single-use consumption.
   Insert exactly one approved operator with use gated pending authenticated
   handoff. Require exactly one affected row for each intended insert.
   Persist the matching closed delivery gate in the same unit. Its physical
   storage, ownership and lock rights remain open under H.11.
5. Advance exactly one matching PENDING row to INITIALIZED at revision r+1.
   Match installation, generation, state version and revision r. Preserve
   provenance. Reject overflow, stale predicates and unexpected row counts.
   Finalize the matching operation outcome. Append one durable transition
   success last, unique per operation and resulting scope revision.
   Verify existence and agreement of all records before commit.
6. Roll back the complete unit on any known pre-commit failure. Confirm
   the outer commit before reporting success. Observe committed records
   independently. A later receipt can release only its matching gate.
   INITIALIZED alone grants neither credential use nor service readiness.

The local atomic unit excludes external arbitration, network delivery and
external logs. Failure of an external notification after commit cannot undo
the transition. Preserve the committed outcome and reconcile delivery.
Local unique keys alone cannot provide cross-cluster single use.

## 12M.16-19 | Idempotency and concurrent writers

| Situation | Required decision |
|---|---|
| AB01b, same operation and identical request after success | No additional protected writes. Only separately authorized status can disclose bounded outcome and historical/current revisions. Never reissue credentials. |
| AB02c, same key with changed binding | Deny without modifying history. Use indistinguishable external denials for unauthorized lookups of present and absent operations. |
| AB06b, simultaneous identical requests | Serialize and re-read. At most one creation. The follower observes a resolved replay or holds an uncertain outcome. |
| AB06c, different operations and targets | In a healthy race one wins. The second sees the advanced scope and cannot create, consume or emit success. No winner is required during loss of authority. |
| AB06d, administrator races initialization | Apply the same serialization order. Recheck eligibility and revision. Block removal of the last eligible operator. Preserve unrelated accounts. |

A retry of an aborted attempt retains its original binding. Changed authority
or a changed request needs a separate reviewed decision. A committed marker
without matching history requires reconciliation, never speculative repair.

## 12M.20-22 | Failure and retry boundary

| Evidence | Action |
|---|---|
| Confirmed rollback | Verify no surviving local effects. Recheck external claim disposition before considering another attempt. |
| Lost reply, uncertain commit or changed writer | Freeze mutation retries. Compare operation, event, consumption, gate and revision on the authoritative writer against independent deployment history. Fence former writers. |
| Confirmed commit with lost response | Return bounded status only with separate permission. Keep delivery closed until a verified matching receipt. |
| Inconclusive or conflicting evidence | Hold writes and escalate to H.13. Absence on a replica cannot prove rollback. |

Require an approved finite attempt cap, absolute deadline, per-lock timeout
and trusted clock before the first attempt. Count the initial attempt.
Share the budget across reconnects and replicas. Stop at either limit.
After a confirmed abort use a new transaction and revalidate all facts.
No automatic retry on timeout alone. Unknown policy, stale authority or a
missing budget denies retry. Numeric limits and the durable budget authority
remain open. Test values in the matrix are synthetic.

## 12M.23-24 | Review boundary

Require independent review of role choice, credential issuance, lock rights,
all supported isolation levels, audit redaction, external claim lifetime,
withdrawal, disaster recovery and the deployment cutover. No DDL, grants,
runtime policy, migration or activation is approved. H.15 requires separate
execution evidence for all 62 AB subcases. Direct citations provide traceability only.

## R1.5-7 | Admission and identity (12N.8-10)

Apply these refinements to the preceding transaction. Authenticate before
lookup. Classify existing operations before testing unused approval and
PENDING, which apply only to new work. Deny missing or revoked authority
without exposing history. An approval for another namespace cannot be
substituted, even with identical local ID. Require independently current
ledger evidence. Hold a restored marker or unexplained inventory for
reconciliation. Reject unsupported versions and stale expected revisions.
Reject an unrepresentable next revision before arithmetic. A synthetic
maximum revision tests the guard separately from reachable fresh states.

Freeze the typed store tuple, installation, original volume, authorized
generation, operation, executor, duty, purpose, issuer namespace, approval
ID, expected revision, target, role and immutable issuance reference.
Compare every field under one approved encoding version. Reject unknown
versions. A new attempt ID never changes the logical request. Re-observe
authenticated writer, actual generation, fence, trusted time, ledger,
revocation and claim disposition on every connection and after waiting.
A changed writer requires reconciliation and renewed fencing evidence.
A generation change invalidates mutation under the old binding. Historical
lookup remains a separate decision. Never rewrite a binding on reconnect.

## R1.8-11 | Replay and competing claims (12N.11-14)

For an exact committed operation classify ALREADY_INITIALIZED internally.
Only a separately authorized exact status request receives that outcome
and the historical and current revisions. A later revision cannot change
the original outcome. Reject changed inputs. Expose one opaque denial for
unauthorized requests regardless of existence. Apply the same denial to
mismatched and absent lookups. Keep detailed reasons in restricted evidence.
Do not return a credential or grant a mutation through lookup.

An identical follower waits only within bounds. An in-flight writer has
no confirmed result. A lost reply can coexist with durable success.
HOLD until independently resolved. Require corroborating operation,
consumption, transition event, scope history and gate or verified release.
A follower never inherits the winner's status rights.

For distinct operations distinguish local consumption from the independent
claim authority's state. Only the winner consumes locally. Record the
loser's claim as absent, released, outstanding or unknown. Neither silence
nor rollback releases an external claim. Require authoritative disposition
and exclusion of the old writer before any competing attempt proceeds.
Treat outstanding or ambiguous claims as HOLD. A confirmed abort permits
a new decision only after independent release or proven non-acquisition.
The claim service and its durability protocol require separate approval.

## R1.12-14 | Administrative boundary and commit (12N.15-17)

Propose denial of administrative principal creation, disablement and
eligibility changes while PENDING. A conflicting pre-existing row in a
test represents invalid history. It cannot authorize an administrator.
After verified handoff, test separately approved administrative operations
under H.11. Always protect the last eligible operator.

Serialize even absent targets through the installation boundary. Use the
same scope-first order for all writers and canonical target order regardless
of arrival. A two-target lock fixture exercises ordering without authorizing
a second operator. Test each approved isolation level separately. Under
read committed require a fresh authoritative read after waiting. At stronger
snapshot levels reject stale views and restart only after confirmed abort
and fresh authorization. A serialization error requires proof of final
transaction outcome. Unknown isolation or missing lock-release evidence
blocks reuse. Verify bounded release after success, abort and disconnect.

Check exactly one matching mandatory success before outer commit. Missing,
duplicate or mismatched success aborts the unit. Classify outer rejection
with proven rollback as ZERO. Transport loss during commit is HOLD even
if the client saw an exception. Never infer commit from a savepoint.

## R1.15-17 | Audit, custody and disclosure (12N.18-20)

Mandatory local append failure aborts all protected changes. Require a
bounded refusal record in the separate durable failure channel. If that
channel fails, block further privileged work, alert independently and
reconcile without claiming a recorded refusal. After commit preserve the
original event and consumption. Redeliver only that event ID within a
separate finite delivery budget. Alert on exhaustion.

Enforce closed-gate denial at every credential-use path including cached
decisions. Verify the independent actor behind all logins, delivery issuer,
delivery ID, operation, installation, target, credential revision, validity,
custody and matching gate. Serialize confirmation and release together.
Wrong or stale receipts leave the gate closed. A duplicate cannot release
twice. Unknown custody requires approved replacement even after a late
receipt. Preserve disabled status. Neither status nor reconciliation alone
can release the gate. Retain the original success across all outcomes.

## R1.18-19 | Limits and withdrawal (12N.21-22)

Propose one durable independent budget authority keyed by installation
and logical operation across all replicas. It atomically reserves one
attempt before dispatch and deduplicates reservation by attempt ID.
A reservation authorizes one dispatch only. Never refund on local abort.
A lost allocation reply requires lookup before further action. Deny on
missing authority, clock loss or exhaustion. Cap each wait by the remaining
absolute window. Recheck after acquisition and before final decision.
The final slot admits at most one contender. No fresh budget on reconnect.

Withdrawal effective before the final decision requires abort. If ordering
through commit is unknown, withhold success and reconcile. An independently
confirmed earlier commit stands despite later withdrawal. Fence the former
writer before promotion can admit work. Missing authoritative receipt,
divergent history or uncertain fencing prevents retry even on a healthy
new primary. Require independent deployment history and current authority.

## R1.20 | Evidence accounting (12N.23-24)

Judge protected effects per attempt and per logical operation, then compare
global totals. ONE includes all records of one coherent transition. ZERO
allows no protected change attributable to that attempt. Validate each
competing committed change against its own identity. HOLD stops new
protected work and success disclosure while permitting separately authorized
observation and reconciliation. Neither ZERO nor HOLD erases independent
budget reservations, external claim evidence, refusal records or alerts.
Require separate attribution of each and flag unexplained changes. A
reconciliation decision alone cannot perform repair or initialization.

## 12O-R1.6-8 | R01. Proving the delivery gate (12O.20)

Use fresh isolated fixtures for each variant. Require independent evidence
of the starting state before evaluating a denial. Missing evidence invalidates
the trial. No fixture grants production authority.

| Fixture | Verified state | Delivery and access |
|---|---|---|
| F1 | PENDING revision 1, no operator or initialization success | No credential or gate. Only a starting control. |
| F2 | INITIALIZED revision 2 after confirmed ONE, one eligible operator apart from the gate | Matching usable issuance in verified custody, gate closed, zero receipts. Access must fail specifically at the gate. |
| F3 | Same installation, operator, issuance and revision 2 after authorized handoff | Exactly one receipt, release and confirmation event. The same permitted action must succeed. |

For F2 establish identity, validity, role and authorization for the synthetic
action independently. Confirm the outer commit using a separate observer.
Verify gate attribution through protected evidence without disclosing the
reason externally. Pair each access path with a fresh F2 to F3 control.
Hold principal, credential, policy and permitted action constant. Exercise
cold and cached paths independently. Reject the trial if another condition
could account for the denial or if the positive control fails. Never record
credential material. No product cache behavior is assumed.

The verifier binds the exact receipt and commits confirmation with release.
F3 retains the original transition success, operation and consumption.
A confirmation is a separate event. No second operator, rotation, activation
of a disabled account or revision advance is permitted. Unknown custody
disqualifies the F3 path even if a late receipt arrives. Use a separate
clean fixture for the positive control.

## 12O-R1.9-11 | R02. Ordered contention and release (12O.17)

For the two-target control declare canonical synthetic keys A before B.
For both arrival orders observe acquisition of installation serialization,
then scope, then A and B. Record acquisition independently of request order.
For absent targets serialize at installation and scope before checking
absence. Do not infer a lock on a nonexistent row. Use distinct sessions
and separate contenders for release observations. Check actual ownership
while held, then acquisition by a fresh observer and absence of old ownership
within a synthetic two-second observation window after each terminal event.
On disconnect start that window at confirmed server-side termination.
If termination cannot be confirmed within the separate two-second cleanup
budget, fail the release check and quarantine the session. A timeout alone
proves neither release nor rollback. Never reuse a disconnected session.

| Proposed test profile | Controlled loser after a confirmed winner | Independent observation |
|---|---|---|
| Read committed | Wait before the authoritative read. Re-read after the winner commits and reject the stale request. | Winner revision visible to loser, no second transition. |
| Repeatable read | Establish an older snapshot, then force a conflicting scope update in an isolated fixture. Require confirmed abort before reconsideration. | No stale commit. A fresh transaction sees the winner. |
| Serializable | Force the same conflicting update after the winner commits. Require confirmed abort for that controlled loser. | Verify termination and winner history from an independent transaction. |
| Unknown or unapproved | Deny admission before mutation. | ZERO and no retry under an assumed profile. |

These are proposed fixture outcomes for review. No isolation profile is
enabled here. Record unsupported profiles as unexecuted. If a scheduled
conflict was never established, mark the trial inconclusive. An uncertain
abort is HOLD. The profile table does not predict every possible schedule.

## 12O-R1.12-14 | R03. Budget and dispatch evidence (12O.22)

Use controlled elapsed time from the first budget allocation. For T78
admit a validated retry at 9.5 seconds of the ten-second window. Keep
the lock unavailable beyond 10.0 seconds. The remaining 0.5 seconds
caps the nominal two-second wait. At or after 10.0 no new mutation or
dispatch is allowed, including an acquisition exactly at the boundary.
Require rollback evidence and independent release observation. Treat
unknown outcome as HOLD. Cleanup time never extends execution authority.

| Lost response | Required observation | Permitted action |
|---|---|---|
| Allocation before dispatch | Look up the same operation and attempt at the independent budget authority. Prove one charge and unused dispatch right. | If still eligible, consume that right once. No new allocation. |
| Allocation unresolved | Neither charge nor dispatch status can be established. | HOLD, no dispatch, refund or replacement reservation. |
| Dispatch already accepted | Obtain independent dispatch and transaction evidence. | Never redispatch this attempt. Reconcile before any retry decision. |

Reserve and consume the dispatch right atomically at its authority against
the same attempt identity. Separate allocation and dispatch observations.
A confirmed non-commit can permit a distinct attempt only under R1.18-19.
An unavailable authority or unproven single-use guarantee blocks execution.

## 12O-R1.15-16 | R04. Withdrawal and outer commit (12O.23)

Require independently ordered evidence for authorization, withdrawal and
outer commit. Bind the evidence to the same operation, attempt, generation
and fence. Client timestamps or a final application check alone cannot
establish order. A proven commit interlock is a prerequisite for admission.
Its implementation and independent validation remain open.

| Ordering | Decision |
|---|---|
| Withdrawal before admission | Deny, ZERO. |
| Withdrawal while waiting or before final decision | Revalidate and abort, require ZERO. |
| Effective after the final check but before commit, enforceable interlock | Prevent commit, prove rollback and ZERO. |
| Interlock lost in flight or ordering uncertain | HOLD, suppress success, fence and independently reconcile. |
| Observed commit despite proven earlier withdrawal | Record a failed safety control. Preserve evidence, stop further work and escalate. Never label this ZERO. |
| Confirmed commit precedes withdrawal | Preserve ONE. Deny further use of withdrawn authority. Require separate current permission for status. |

No automatic compensation, credential release or second dispatch follows
from reconciliation. An unknown writer or a missing authoritative receipt
continues to block progress under R1.18-19.
