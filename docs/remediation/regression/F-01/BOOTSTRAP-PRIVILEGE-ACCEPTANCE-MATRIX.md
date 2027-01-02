# Bootstrap privilege acceptance matrix

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Read the [privilege design](../../BOOTSTRAP-PRIVILEGE-DESIGN.md),
[parent matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md),
[offline plan](BOOTSTRAP-DECISION-TEST-PLAN.md) and
[persistent matrix](BOOTSTRAP-PERSISTENT-ACCEPTANCE-MATRIX.md).

V IDs are independent planned privilege cases. K and P columns list existing
references for the same parent. A dash means no prior direct reference.
AB12c gains V cases without changing earlier registers. No citation counts as a pass.

## Execution and evidence requirements

Use an isolated approved fixture after separate authorization. Establish a clean
positive control, vary one condition per trial and repeat with a clean control.
Record each variant, path, enabled replica and connection mode separately.
Record build, fixture, policy revision, scope, generation, role OIDs, backend,
effective permissions, decision code and redacted before/after counts.
Use synthetic opaque IDs and independent observations after transaction end.
Never retain credentials, principal snapshots or raw errors.

For a rejected or confirmed aborted mutation require no protected change,
no new consumption or success and a bounded refusal or failure record.
For post-commit delivery faults preserve the committed result. For uncertain
outcomes suspend retries pending independent reconciliation. Compare direct and
indirect paths. An unavailable observation is inconclusive and blocks acceptance.
For positives verify exact affected rows, unchanged unrelated objects and
mandatory audit. Use separate grants for each operation. Repeat on reused
sessions, after reconnect and after revocation. A missing policy blocks execution.

## Cases

| ID | Parent | Actor | Stimulus | Required observation | Related K | Related P | Status |
|---|---|---|---|---|---|---|---|
| V01 | AB05a | API deployment | Remove every direct and inherited bootstrap input | Binding check alone clears | K14, K31 | - | NOT RUN |
| V02 | AB05a | API deployment | Supply present, empty, inherited, masked or unresolved binding separately | Block each deployment without disclosing values | K14, K31 | - | NOT RUN |
| V03 | AB12a | API | Run ordinary authenticated requests on each replica | Approved business access works without lifecycle writes | - | P35, P63 | NOT RUN |
| V04 | AB12a | Readiness | Request compatible healthy projection then simulate query failure | Only bounded health fields, fail closed on error, no repair | - | P35, P63 | NOT RUN |
| V05 | AB12b | API startup | Start two replicas against empty or locked storage | No provisioning call or account creation | - | P33, P91 | NOT RUN |
| V06 | AB12b | Serving duties | Attempt each privileged signature and each direct lifecycle write | Deny every path with no residue | - | P33, P91 | NOT RUN |
| V07 | AB12b | Worker and collector | Compare pool, reconnect, raw leadership and lease identities | Only approved distinct duty logins, no lifecycle authority | - | P33, P91 | NOT RUN |
| V08 | AB12b | Simulator | Inspect inherited inputs and startup path | No database binding, bootstrap input or connection | - | P33, P91 | NOT RUN |
| V09 | AB12b | Seed | Run catalog and demo seed with prior disabled account | Preserve account and history, no bootstrap call | - | P33, P91 | NOT RUN |
| V10 | AB12c | Administrator | Disable approved synthetic non-bootstrap target once under current independent grant | One target disabled and one correlated success, lifecycle unchanged | - | - | NOT RUN |
| V11 | AB12c | Administrator | Omit approval or use expired or revoked authority in separate trials | Deny each before change, bounded refusal event | - | - | NOT RUN |
| V12 | AB12c | Administrator | Substitute target, scope, revision or request independently | Deny every substitution without target disclosure | - | - | NOT RUN |
| V13 | AB12c | Administrator | Request a role change or self-escalation with disable authority | Deny both, preserve all memberships and roles | - | - | NOT RUN |
| V14 | AB12c | Administrator | Request reactivation or rotation with ordinary admin permission | Deny both and retain disabled state | - | - | NOT RUN |
| V15 | AB12c | API login | Present valid administrative request using ordinary pool identity | Deny despite otherwise valid request | - | - | NOT RUN |
| V16 | AB12c | Administrator | Withdraw permission then repeat on cached and new sessions | Both denied, no stale authority | - | - | NOT RUN |
| V17 | AB12c | Administrator | Attempt to disable last otherwise eligible operator under approved policy | Verify survivor guard, block lockout and record refusal | - | - | NOT RUN |
| V18 | AB12c | Administrator | Fail mandatory local audit during approved disablement | Rollback target, no success, correlate failure without secrets | - | - | NOT RUN |
| V19 | AB12c | Administrator | Replay successful disablement after revision advance | No second change or duplicate success | - | - | NOT RUN |
| V20 | AB12d | Each login | Inspect direct table, column, sequence and schema access independently | Only reviewed dependencies, no broad table override | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V21 | AB12d | Each login | Introduce an inherited grant via intermediate membership in a fixture | Reject excess access and block release | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V22 | AB12d | Each login | Introduce a settable but non-inherited owner path | Detect assumption path and block release | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V23 | AB12d | Each owner | Check login, ownership, schema creation and RLS bypass | No routine owner can log in, own tables, replace dependencies or bypass RLS | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V24 | AB12d | Delegation | Test object grant option and membership admin option separately | No delegation from caller or executor | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V25 | AB12d | Creator | Compare PUBLIC execution on existing, replaced and new signatures | No unintended exposure, including creator defaults | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V26 | AB12d | Executor | Vary temporary and writable schema objects and overloads | Only reviewed dependencies resolve or execution stops | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V27 | AB12d | Receipt verifier | Attempt activation, target substitution and role reassignment | Reject each, no gate or account change | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V28 | AB12d | Migrator | Complete approved isolated migration window | Only approved DDL and ledger effects, independent withdrawal evidence | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V29 | AB12d | Migrator | Fail, time out and disconnect in separate windows | Prove termination and withdrawal for each or block rollout | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V30 | AB12d | Migrator | Supply bootstrap input or request lifecycle operation | Reject bootstrap input before grant and deny lifecycle dispatch during window in separate trials, no account effect | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V31 | AB12d | Restricted reader | Request a lock beyond approved read access | No widening of column rights, block unapproved dependency | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V32 | AB01d | Provisioner | Fail before first marker commit after valid fresh claim | No local residue, reconcile external claim | K17, K26 | P05, P06 | NOT RUN |
| V33 | AB01a | Initializer | Complete authorized pending revision once | Exactly one approved operator, transition, consumption and success | - | P13 | NOT RUN |
| V34 | AB01c | Initializer | Reuse provisioning approval or present expired init approval | Deny both, pending revision preserved | K01, K02, K46, K47 | P12 | NOT RUN |
| V35 | AB05b | Provisioner | Vary executor, scope and generation individually | No reservation on mismatched evidence | K03, K04, K19, K21, K22, K37, K38 | P37, P50 | NOT RUN |
| V36 | AB05c | Adopter | Offer empty legacy storage without attestation | No adoption or fresh fallback | - | P09, P45 | NOT RUN |
| V37 | AB08b | Adopter | Adopt independently verified history after migration withdrawal | One adopted marker, no account changes | - | P10, P70, P90 | NOT RUN |
| V38 | AB11a | Recovery | Rotate approved credential during lockout | Only approved target changes, old credential invalid, replacement gated | - | P40 | NOT RUN |
| V39 | AB11b | Recovery | Replay a grant or substitute account | No replacement, no second consumption | - | - | NOT RUN |
| V40 | AB11c | Recovery | Fail after account change before commit | Rollback repair and success, preserve gate history | - | - | NOT RUN |
| V41 | AB11d | Recovery | Request activation on rotation approval alone | Deny activation, keep account disabled | - | P29 | NOT RUN |
| V42 | AB11d | Reactivation | Use separately approved activation after custody checks | Only approved activation and matching evidence, no role change | - | P29 | NOT RUN |
| V43 | AB11e | Recovery | Interrupt transfer with unknown custody | No secret replay, require approved replacement | - | P30, P67, P82 | NOT RUN |
| V44 | AB11f | Audit delivery | Lose external acknowledgement until deadline | Bound retries, one stable event ID, alert, no repeated repair | - | P32, P83 | NOT RUN |
| V45 | AB11g | Verifier | Present stale then valid delivery proof | Stale refused, one atomic release and receipt, disabled flag unchanged | - | P31, P65 | NOT RUN |
| V46 | AB07e | Status reader | Compare unauthorized known and unknown requests after lost reply | Identical bounded refusal, no retry | K16, K25, K40 | P21, P73 | NOT RUN |
| V47 | AB07f | Status reader | Query exact authorized historical operation after revision advance | Only bounded outcome and both revisions, no writes | K24, K39 | P22, P74 | NOT RUN |
| V48 | AB07h | Audit | Reverse arrivals with nested sentinels and abort first writer | One committed chain, no exposure or partial success | - | P19, P36, P61, P64, P92 | NOT RUN |
| V49 | AB08f | Any writer | Invalidate fencing after authorization | Both writers blocked pending independent reconciliation | K34, K48 | P26, P81 | NOT RUN |
| V50 | AB12d | Each owner | Use only approved column, return, key and helper dependencies, then remove each separately | Positive action succeeds, missing dependency fails without broader grants | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V51 | AB01a | Initializer | Lock exact pending scope using minimum rights and repeat with stale revision | Only current revision advances once, stale trial has no operator write | - | P13 | NOT RUN |
| V52 | AB11a | Recovery | Acquire scoped target lock then change target revision before a second attempt | One authorized rotation, stale attempt denied, no activation | - | P40 | NOT RUN |
| V53 | AB11g | Verifier | Lock only approved gate and compare matching and stale credential revisions | One exact release, no scope update, stale gate stays closed | - | P31, P65 | NOT RUN |
| V54 | AB12d | Helper owner | Trace identities through nested invoker and definer calls on success and exception | Every edge matches approved owner and mode, caller identity restored | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V55 | AB12d | Publisher | Observe first publication from an independent ordinary session across commit | No PUBLIC execution window, approved signature usable only after commit | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V56 | AB12d | Publisher | Replace a signature while testing old overloads from formerly authorized sessions | No residual inherited access or unintended old entry at cutover | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V57 | AB12d | Publisher | Abort publication after changing defaults in isolated fixture | Prior reviewed permissions preserved, no provisional signature reachable | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V58 | AB12d | Role reviewer | Withdraw direct grant while leaving a combined inheritance and assumption route | Detect residual path and hold release until all paths closed | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V59 | AB12d | Role reviewer | Compare a non-login routine owner with a settable membership and a distinct table owner | Reject assumption even without login, verify separate ownership | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V60 | AB12d | Controller | Present bootstrap settings before requesting migration authority | Refuse before grant, no privileged session or DDL | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V61 | AB12d | Controller | Present lifecycle request inside approved migration window | Independent controller refuses before dispatch, no lifecycle effect | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V62 | AB12d | Controller | Check prior backend and authority reuse after success, timeout, failure and disconnect separately | Prove termination and withdrawal each time or block rollout | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
| V63 | AB01d | Provisioner | Provision one attested unused store with current grant and claim | One PENDING revision 1, operation, consumption, receipt and success, no account | K17, K26 | P05, P06 | NOT RUN |
| V64 | AB01c | Initializer | Use only provisioning or adoption permission on equivalent pending snapshots | Neither substitutes for initialization, preserve revision | K01, K02, K46, K47 | P12 | NOT RUN |
| V65 | AB08b | Adopter | Compare valid adoption with provisioner-only and initializer-only callers on equivalent legacy fixtures | Only adopter succeeds, preserve all principals | - | P10, P70, P90 | NOT RUN |
| V66 | AB05b | Provisioner | Compare authorized caller with adopter-only and initializer-only callers on equivalent fresh stores | Only provisioner may create marker, no operator | K03, K04, K19, K21, K22, K37, K38 | P37, P50 | NOT RUN |
| V67 | AB11g | Verifier | Substitute an unrelated verifier on otherwise matching confirmation | Reject wrong authority, no gate or receipt change | - | P31, P65 | NOT RUN |
| V68 | AB11g | Recovery actor | Confirm own delivery through an alternate login | Reject shared actor, retain gate and disabled state | - | P31, P65 | NOT RUN |
| V69 | AB11g | Verifiers | Race duplicate valid receipts in both arrival orders | One release, one receipt and one confirmation event, no second transition | - | P31, P65 | NOT RUN |
| V70 | AB11e | Verifier | Submit a late matching receipt after loss of custody | Gate closed, approved replacement required, no secret replay | - | P30, P67, P82 | NOT RUN |
| V71 | AB12c | Usage grant administrator | Request principal disablement using only usage grant powers | No account mutation or privilege transfer | - | - | NOT RUN |
| V72 | AB12c | Administrator | Compare permitted disablement with identical target as last eligible operator | First succeeds, second reaches survivor check and is denied | - | - | NOT RUN |
| V73 | AB12c | Two administrators | Synchronize requests against different last two eligible targets and reverse arrival order | Serialize and recheck, at most one disablement and at least one survivor | - | - | NOT RUN |
| V74 | AB12c | Administrator | Withdraw authority after initial check before final decision while waiting for lock | Reject stale authorization, no change or success | - | - | NOT RUN |
| V75 | AB12c | Administrator | Lose proof of revocation ordering during final commit interval | Withhold success, reconcile before further changes, no blind retry | - | - | NOT RUN |
| V76 | AB06e | Recovery and admin | Race authorized repair and disablement on the same target in both orders | Shared serialization, reject stale revision and preserve disablement | - | P93 | NOT RUN |
| V77 | AB11c | Recovery | Abort mandatory local append and observe separate denial channel | No repair or consumption, one bounded durable failure record | - | - | NOT RUN |
| V78 | AB11c | Recovery | Interrupt independent failure recording during failed repair | No protected change, block privileged work and alert without claiming a durable record | - | - | NOT RUN |
| V79 | AB11f | Delivery agent | Lose downstream acknowledgement after independent reader verifies repair commit | Keep prior success and consumption, retry same event only within limits | - | P32, P83 | NOT RUN |
| V80 | AB12a | API replicas | Compare readiness and ordinary requests on fresh, reused and reconnected pooled sessions per replica | Approved identities only, no bootstrap authority or identity carryover | - | P35, P63 | NOT RUN |
| V81 | AB12b | Worker and collector | Compare each replica pool with its raw leadership or lease backend after reconnect | Require separate path evidence, reject mismatched or unverified identities | - | P33, P91 | NOT RUN |

## 11N-R1 | Traceability and trial boundaries

| Finding | Required cases | Evidence focus |
|---|---|---|
| 11N.7 | V20, V50 | Per-owner physical dependencies |
| 11N.8 | V31, V51-V53 | Positive locks and stale revisions |
| 11N.9 | V26, V54 | Identity at each nested call |
| 11N.10 | V25, V55-V57 | Concurrent publication visibility |
| 11N.11 | V21-V24, V58-V59 | Alternate paths and ownership |
| 11N.12 | V28-V30, V60-V62 | Before, during and after migration |
| 11N.13 | V32-V37, V63-V66 | Separate grant controls |
| 11N.14 | V38-V45, V67-V70 | Independent custody and receipt |
| 11N.15 | V10-V19, V71-V72 | Target eligibility and policy approval OPEN |
| 11N.16 | V16-V17, V73-V76 | Survivor and revocation ordering |
| 11N.17 | V18, V44, V48, V77-V79 | Rollback versus redelivery |
| 11N.18 | V03-V09, V80-V81 | Replica and path identity |

V05 also informs AB06a. V09 also informs AB09b. Both are secondary links
and add no primary credit. For V63 the positive marker is the control for
AB01d rollback. For V73 use two fresh fixtures, reverse arrival order and
require exactly one successful disablement when both requests remain valid
and no infrastructure fault occurs. For V75 preserve an unknown outcome until
independent evidence resolves it. For V78 restore and verify the evidence
channel before resuming privileged work. Keep denied, aborted, committed
and uncertain outcomes distinct in every report.

## Exit criteria

All 81 V cases require independent evidence. Keep all 96 P and 62 AB results separate. H.15 decides parent acceptance. No rollout authority is implied.
