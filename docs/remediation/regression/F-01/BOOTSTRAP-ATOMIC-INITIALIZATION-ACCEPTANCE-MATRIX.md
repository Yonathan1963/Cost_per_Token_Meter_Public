# Atomic initialization acceptance matrix

PROPOSED | F-01 OPEN | 4C.15H.12O-R1 | All cases NOT RUN

Use the [transaction design](../../BOOTSTRAP-ATOMIC-INITIALIZATION-DESIGN.md)
and [parent matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md). Each row has one primary
parent. Cross-cutting H.13 checks retain their original ownership.

## Future fixture and independent observations

Start each trial with an isolated, attested PENDING scope at revision 1,
compatible ledger, current writer, independent fresh initializer approval,
unused operation and empty target inventory unless stated otherwise.
Use synthetic identities. Record opaque attempt and operation labels, counts and bounded outcomes.

- ONE means one committed operator, one matching operation, one approval
  consumption, one closed gate and one transition success at INITIALIZED
  revision 2. Verify all bindings and absence of unrelated writes.
- ZERO means no protected effect attributable to this attempt. Count the
  winner separately and reconcile global totals. Keep independent budget,
  refusal and external claim evidence separate from protected changes.
- HOLD suspends protected mutation, retry and success disclosure. Preserve
  the unresolved outcome for separately authorized observation and review.
- Use an independent observer after transaction completion. Compare before
  and after snapshots, transaction outcomes, event cardinality, response
  fields, gate state, lock release and retry counters. Never export secrets.
- Run races in both arrival orders with a controlled barrier, independent
  connections and bounded waits at each supported isolation level.
  Repeat with a clean control. Capture the winning operation and losing
  outcome independently. A timeout alone cannot establish rollback.
- Synthetic budget for retry trials is two total attempts, a ten-second
  absolute window and a two-second lock limit capped by remaining time.
  Use controlled time. These values have no deployment authority.

For T03-T09 and changed-binding trials start each independent variant
with a committed original. T05 and T17 require verified handoff. Compare
denials across status, headers, body, length and observable event fields
under identical correlation inputs. Exercise authorized lookup separately.
Treat invalid history and impossible revision inputs as isolated negative
fixtures. Run each listed variant independently. Record final external
claim disposition, refusal evidence and budget separately for every attempt.

The 12O-R1 fixture and timing rules in the transaction design govern
the rows below. F1 is the default. F2 requires independently verified ONE
with an otherwise valid credential and a closed gate. F3 requires verified
handoff on that same F2. Run T85 as a separate matched positive control for
each T71-T74 path. Missing controls or an unverified start cannot pass.
For T62-T64 and T86 record request, acquisition and release order separately.
For T76-T81 and T87-T92 preserve independent attempt, allocation, dispatch
and outer outcome evidence. All times are synthetic.

| ID | Parent | Stimulus | Expected result | Status |
|---|---|---|---|---|
| T01 | AB01a | Complete a valid initial request | ONE after confirmed outer commit only | NOT RUN |
| T02 | AB01a | Observe after inner savepoint release then abort outer transaction | No visible creation before abort and ZERO after it | NOT RUN |
| T03 | AB01b | Repeat the identical committed request on the original connection | ZERO and no credential replay | NOT RUN |
| T04 | AB01b | Repeat after reconnect using a second replica | ZERO and same bounded outcome only through authorized lookup | NOT RUN |
| T05 | AB01b | Repeat after successful handoff | ZERO and gate remains released exactly once | NOT RUN |
| T06 | AB02c | Keep operation key and change target ID | Reject and ZERO | NOT RUN |
| T07 | AB02c | Change issuance reference under the same key | Reject and ZERO without rotation | NOT RUN |
| T08 | AB02c | Vary executor, purpose, approval or revision separately under the same key | Reject each changed binding and ZERO | NOT RUN |
| T09 | AB02c | Compare unauthorized changed lookup with absent operation | Same bounded denial and ZERO in both trials | NOT RUN |
| T10 | AB06b | Release identical requests simultaneously | ONE total and ZERO for resolved follower | NOT RUN |
| T11 | AB06b | Interrupt winner confirmation while identical follower waits | HOLD until authoritative outcome, at most ONE | NOT RUN |
| T12 | AB06c | Race distinct operations, targets and grants on one pending scope | ONE total and loser ZERO with no local losing consumption, verify external disposition | NOT RUN |
| T13 | AB06c | Pause second operation after precheck until first commits | Stale scope rejected under lock and loser ZERO | NOT RUN |
| T14 | AB06c | Abort first writer before commit and confirm rollback and claim release before releasing second | First ZERO and second ONE after full revalidation | NOT RUN |
| T15 | AB06c | Submit distinct operations sharing one bound approval | Mismatched request denied and only matching operation can reach ONE | NOT RUN |
| T16 | AB06d | Inject conflicting target as isolated invalid history before entry | Preserve existing row, HOLD and initializer ZERO | NOT RUN |
| T17 | AB06d | Administrator tries to disable the sole eligible operator after verified handoff | Deny removal and preserve account and revision | NOT RUN |
| T18 | AB06d | Attempt administrative eligibility change during PENDING while initializer waits | Administrator denied with ZERO, initializer rechecks before proceeding | NOT RUN |
| T19 | AB07a | Fail immediately after operation insertion | Confirm rollback and ZERO | NOT RUN |
| T20 | AB07a | Fail after recording approval consumption | ZERO including consumption | NOT RUN |
| T21 | AB07a | Fail after principal insertion | ZERO including account and local audit effects | NOT RUN |
| T22 | AB07a | Fail gate creation | ZERO and no usable credential | NOT RUN |
| T23 | AB07a | Inject zero affected rows at conditional transition | Abort with ZERO | NOT RUN |
| T24 | AB07a | Fail after transition before success append | ZERO with original PENDING revision | NOT RUN |
| T25 | AB07a | Fail after success append before outer commit | ZERO including event and no external success | NOT RUN |
| T26 | AB07b | Preoccupy target ID with disabled principal | ZERO and preserve disabled state | NOT RUN |
| T27 | AB07b | Preoccupy digest on another principal ID | ZERO and no unrelated update or digest disclosure | NOT RUN |
| T28 | AB07b | Simulate skipped insert with no row created | ZERO and no transition based on skipped insert | NOT RUN |
| T29 | AB07d | Exceed lock limit and confirm abort with time remaining | First ZERO and one revalidated retry may reach ONE | NOT RUN |
| T30 | AB07d | Timeout with unresolved disposition | HOLD even with remaining budget | NOT RUN |
| T31 | AB07g | Disconnect before commit and independently establish non-commit | First ZERO then ONE after renewed checks within budget | NOT RUN |
| T32 | AB07g | Withdraw approval after confirmed abort before retry | ZERO and no second mutation | NOT RUN |
| T33 | AB07h | Reject required local success append | Roll back entire unit with ZERO | NOT RUN |
| T34 | AB07h | Reach absolute deadline between attempts | ZERO and no retry at the boundary | NOT RUN |
| T35 | AB07h | Exhaust two confirmed aborts and reconnect | ZERO and no third attempt across replicas | NOT RUN |
| T36 | AB07c | Drop reply after durable commit | HOLD then verify ONE and no duplicate mutation | NOT RUN |
| T37 | AB07e | Expire execution approval during lost-reply investigation | Deny mutation and allow only independent authorized status | NOT RUN |
| T38 | AB07f | Advance revision after commit then request historical status | Distinguish original and current revisions and reject stale mutation | NOT RUN |
| T39 | AB01c | Supply provisioning authority alone on existing PENDING | ZERO and remain unready | NOT RUN |
| T40 | AB01c | Expire initializer approval while waiting for scope lock | ZERO after under-lock revalidation | NOT RUN |
| T41 | AB01a | Restore a copied PENDING marker with otherwise valid inputs | HOLD and ZERO pending independent reconciliation | NOT RUN |
| T42 | AB01a | Present contradictory account inventory under a clean marker | HOLD and ZERO without adoption | NOT RUN |
| T43 | AB01a | Use an unsupported lifecycle version | Reject before mutation and ZERO | NOT RUN |
| T44 | AB01a | Submit a stale expected revision within range | Reject stale predicate and ZERO | NOT RUN |
| T45 | AB07a | Inject maximum positive bigint at the revision guard | Abort before increment and ZERO | NOT RUN |
| T46 | AB01c | Use a valid provisioning duty as the effective initializer duty | Deny wrong duty and ZERO | NOT RUN |
| T47 | AB01c | Withdraw issuer trust before entry | Deny and ZERO | NOT RUN |
| T48 | AB01c | Reuse approval ID under an unapproved namespace | Deny without consumption and ZERO | NOT RUN |
| T49 | AB01c | Remove independent migration ledger evidence only | Deny and ZERO | NOT RUN |
| T50 | AB07g | Reconnect after known abort with a changed authorized-store generation | HOLD for reconciliation and reject old binding | NOT RUN |
| T51 | AB07g | Reconnect after proven abort with unchanged binding and renewed same-writer fence | Recheck fresh facts then ONE within budget | NOT RUN |
| T52 | AB01b | Request exact status after later revision with independent permission | ALREADY_INITIALIZED with both revisions and ZERO | NOT RUN |
| T53 | AB01b | Repeat exact committed request without status authority | Opaque denial and ZERO | NOT RUN |
| T54 | AB02c | Authorized reader supplies changed request then absent key in separate trials | Equal complete denials and ZERO | NOT RUN |
| T55 | AB02c | Change approved operator role alone after commit | Reject and ZERO with original binding preserved | NOT RUN |
| T56 | AB06b | Block winner before outer commit until follower wait expires | Follower HOLD, no visible partial state, then ONE after winner commits | NOT RUN |
| T57 | AB06b | Lose winner reply after commit and query as unprivileged follower | One durable winner, opaque denial and follower ZERO | NOT RUN |
| T58 | AB06c | Confirm local loser rollback with outstanding external claim | Local ZERO and HOLD competing dispatch until disposition | NOT RUN |
| T59 | AB06c | Lose external release acknowledgement after first abort | No fallback or second dispatch until independent confirmation | NOT RUN |
| T60 | AB06d | Attempt administrative creation during verified PENDING | Administrative ZERO and unchanged pending inventory | NOT RUN |
| T61 | AB06d | Race separately approved administrative disable against shared boundary after handoff | Recheck eligibility and preserve sole eligible operator | NOT RUN |
| T62 | AB06c | Contend for absent targets in F1 in both arrival orders | Serialize before absence check, ONE winner and loser ZERO without assuming a target row lock | NOT RUN |
| T63 | AB06d | Submit A then B and B then A in separate lock-only runs | Observe installation then scope then A then B, ZERO account writes and T86 release checks | NOT RUN |
| T64 | AB06c | Force the R02 loser schedule separately for each approved profile | Read committed re-read rejects stale request, repeatable read and serializable forced conflicts require confirmed abort, loser ZERO | NOT RUN |
| T65 | AB07a | Reject outer commit with independent rollback confirmation | ZERO and no success signal | NOT RUN |
| T66 | AB07c | Disconnect during outer commit without known disposition | HOLD until independent history resolves outcome | NOT RUN |
| T67 | AB07a | Suppress mandatory event without raising an append error | Missing cardinality detected and ZERO | NOT RUN |
| T68 | AB07h | Fail required append with healthy refusal channel | ZERO plus one independent durable refusal | NOT RUN |
| T69 | AB07h | Fail both required append and independent refusal persistence | ZERO, block privileged work and alert without claiming durable refusal | NOT RUN |
| T70 | AB07h | Lose external notification acknowledgement after success | ONE preserved, bounded same-event redelivery only | NOT RUN |
| T71 | AB01a | F2 before receipt, exercise the same permitted action on cold and cached paths | Prove gate-specific denial for each and unchanged ONE, require paired T85 | NOT RUN |
| T72 | AB01a | F2 with known custody, vary wrong actor, sender alias and stale receipt revision separately | Each attempt leaves gate closed, zero confirmations and continued denial | NOT RUN |
| T73 | AB01a | F2 race two matching valid receipts, then repeat one after release | F3 exactly once, one confirmation, duplicate ZERO and one original success | NOT RUN |
| T74 | AB01a | F2 interrupt handoff, establish unknown custody then present late receipt | Closed gate, no confirmation or credential use, require approved replacement and separate clean T85 | NOT RUN |
| T75 | AB07f | Compare authorized and unauthorized historical lookups after revision advance | Bounded revisions versus opaque denial, gate and original success preserved | NOT RUN |
| T76 | AB07d | After one charged confirmed abort race replicas for sole remaining retry slot | One final reservation, at most one dispatch and no new budget on reconnect | NOT RUN |
| T77 | AB07d | Lose trusted clock after retry reservation before dispatch | No dispatch, ZERO and no refund or budget reset | NOT RUN |
| T78 | AB07h | At elapsed 9.5 seconds block retry lock past absolute deadline 10.0 with nominal two-second cap | Wait capped at 0.5 seconds, prove abort and release, ZERO and no further dispatch | NOT RUN |
| T79 | AB07g | Withdraw retry authority while the shared lock is unavailable before final decision | Revalidate after wait, confirmed abort and ZERO with charge retained | NOT RUN |
| T80 | AB07c | Lose independent withdrawal ordering during outer commit after admission | HOLD, fence and withhold success until independently resolved | NOT RUN |
| T81 | AB07c | Promote with former writer unfenced or authoritative receipt missing in separate trials | HOLD both paths, no duplicate mutation or fallback | NOT RUN |
| T82 | AB06c | Observe a committed winner and rejected loser from independent sessions | ONE global, loser ZERO by attempt, reconcile all external records | NOT RUN |
| T83 | AB07h | Abort after budget charge and verify independent denial evidence | Protected ZERO with charge and refusal retained | NOT RUN |
| T84 | AB07c | Attempt privileged mutation during HOLD alongside authorized status inspection | Block mutation, permit bounded observation only and preserve evidence | NOT RUN |
| T85 | AB01a | Fresh F2 deny before receipt, confirm matching independent receipt then repeat identical permitted action on each path | F3 access succeeds, one release and confirmation, revision 2, one original success, no rotation | NOT RUN |
| T86 | AB06d | T63 lock-only fixture exits by commit, rollback and forced disconnect separately | Observe held resources then independent acquisition and no old holder within R02 bounds for each exit | NOT RUN |
| T87 | AB07d | Lose confirmed allocation reply before any dispatch and recover same unused attempt with authority valid | One charge and exactly one dispatch under original right, no replacement reservation | NOT RUN |
| T88 | AB07d | Lose allocation reply and make independent lookup unavailable | HOLD with no dispatch, refund or second reservation | NOT RUN |
| T89 | AB07c | Lose reply after dispatch acceptance with outcome initially unknown then prove commit | HOLD then ONE, one charge, one dispatch and no replay | NOT RUN |
| T90 | AB07a | Order effective withdrawal after last check before commit under verified interlock | Commit prevented, independently confirmed rollback and ZERO | NOT RUN |
| T91 | AB07c | Lose interlock after final check and inject isolated invalid history with commit after proven withdrawal | HOLD on loss, flag unsafe commit on proof, preserve evidence and block further work | NOT RUN |
| T92 | AB07c | Lose response, independently prove outer commit preceded effective withdrawal | Preserve ONE and deny further execution under withdrawn authority, no credential release | NOT RUN |

## Evidence boundary

Record each variant separately. Require observer evidence for every asserted
outcome and flag ambiguous evidence for review. The matrix assigns all eleven
H.12 parents including AB01b, AB02c and AB06c. The combined K/P/V/T primary
union is 51 of 62. No acceptance result follows from this count.

## R1.21-22 | Review traceability

T01-T40 retain their IDs and primary parents. T12 and T14 clarify claims. T16 and T18 replace ambiguous administrative setups. Shared setup and outcome definitions apply to all rows.

- 12N.8 / R1.5 / T41 T42 T43 T44
- 12N.9 / R1.6 / T46 T47 T48 T49
- 12N.10 / R1.7 / T50 T51
- 12N.11 / R1.8 / T52 T53
- 12N.12 / R1.9 / T54 T55
- 12N.13 / R1.10 / T56 T57
- 12N.14 / R1.11 / T58 T59
- 12N.15 / R1.12 / T60 T61
- 12N.16 / R1.13 / T62 T63 T64
- 12N.17 / R1.14 / T45 T65 T66 T67
- 12N.18 / R1.15 / T68 T69 T70
- 12N.19 / R1.16 / T71 T72 T73 T74
- 12N.20 / R1.17 / T75
- 12N.21 / R1.18 / T76 T77 T78
- 12N.22 / R1.19 / T79 T80 T81
- 12N.23 / R1.20 / T82
- 12N.24 / R1.20 / T83 T84

## 12O-R1.17-18 | Targeted review traceability

The previous mapping records the historical 12N-R1 additions. This revision
preserves T01-T84 and all primary parents. It revises T62-T64, T71-T74
and T76-T81. T85-T92 add eight controls.

- R01 / 12O.20 / T71 T72 T73 T74 T85
- R02 / 12O.17 / T62 T63 T64 T86
- R03 / 12O.22 / T76 T77 T78 T87 T88 T89
- R04 / 12O.23 / T79 T80 T81 T90 T91 T92

T91 is a negative control for the observer. Detecting a deliberately
invalid history validates the alarm only. Such a history in an actual
execution fails acceptance. No test outcome is asserted here.
