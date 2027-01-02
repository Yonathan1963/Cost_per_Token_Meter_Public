# Persistent bootstrap acceptance matrix

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Source commit a5c366e661d4c0eafd463cce1f28e707b75843bc. See the [schema design](../../BOOTSTRAP-PERSISTENT-SCHEMA-DESIGN.md), [parent matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md) and [offline plan](BOOTSTRAP-DECISION-TEST-PLAN.md). References identify related parent requirements. They confer no acceptance credit.

## Execution protocol

Future isolated PostgreSQL lab only. Use synthetic identities, distinct sessions and disposable storage. Capture approved source and ledger hashes, role and generation, pre/post counts, revisions, bounded outcomes and redacted events. Check committed state from a fresh connection. For races synchronize at a barrier, reverse arrival order and enforce a deadline. For failover retain independent writer and deployment records. Abort on ambiguous lab identity. Record each variant separately. Any missing evidence leaves the case open.

| ID | Parent | Stimulus | Required observation | Status |
|---|---|---|---|---|
| P01 | AB08a | Apply the reviewed schema twice | Second run preserves ledger, principals and marker absence | NOT RUN |
| P02 | AB08a | Change an applied checksum | Stop before later migration or provisioning, preserve ledger | NOT RUN |
| P03 | AB08a | Remove a ledger row, rename one, then add a future version in separate trials | Reject each inconsistent history without repair | NOT RUN |
| P04 | AB08a | Interrupt DDL before ledger insert and then race two migrators | No partial version, lock released, one committed version after recovery | NOT RUN |
| P05 | AB01d | Fail after each local marker write before commit | No scope, operation, consumption or success survives | NOT RUN |
| P06 | AB01d | Revalidate after confirmed abort and provision | One PENDING revision 1 and matching receipt, no operator | NOT RUN |
| P07 | AB01e | Race two installation IDs for one store | One winner and one consumption, no overwrite | NOT RUN |
| P08 | AB01e | Race one installation ID across two stores | At most one binding, loser rejected | NOT RUN |
| P09 | AB05c | Present empty legacy storage without marker | No fresh marker or implicit adoption | NOT RUN |
| P10 | AB08b | Adopt reviewed legacy storage and repeat | One adoption event, unchanged accounts, flags, credentials and producer references | NOT RUN |
| P11 | AB05e | Transfer one approval across operations or stores | No second consumption or unauthorized effect | NOT RUN |
| P12 | AB01c | Use provisioning grant or expired init grant on PENDING | Remain PENDING and unready, no account write | NOT RUN |
| P13 | AB01a | Initialize under exact current grant | One operator and one success, revision advances once | NOT RUN |
| P14 | AB07b | Collide on ID and digest separately | Rollback, preserve PENDING and original principal | NOT RUN |
| P15 | AB06b | Race identical initialization requests | One committed creation and one bounded replay or denial | NOT RUN |
| P16 | AB07a | Omit required event or change operation FK to another scope | Commit rejected, no state advance | NOT RUN |
| P17 | AB07a | Repeat success with different sequence, then with changed operation for same revision | Both duplicate successes rejected | NOT RUN |
| P18 | AB07a | Reuse transition operation with a higher revision | Reject second success, retain original | NOT RUN |
| P19 | AB07h | Fail local event append and exhaust deadline | Rollback with no partial state or unbounded retry | NOT RUN |
| P20 | AB07c | Drop response during commit | No blind retry, reconcile before deciding outcome | NOT RUN |
| P21 | AB07e | Request status after execution expiry with and without separate read authority | Authorized bounded status only, unauthorized response reveals no existence | NOT RUN |
| P22 | AB07f | Change request binding after revision advances | No mutation or disclosure for changed request | NOT RUN |
| P23 | AB07g | Confirm rollback then revoke authority before retry | No retry under stale grant | NOT RUN |
| P24 | AB08d | Switch writer during commit | Block new mutation until authoritative records agree | NOT RUN |
| P25 | AB08e | Promote a replica missing an acknowledged event | Quarantine and withhold readiness | NOT RUN |
| P26 | AB08f | Leave old writer reachable with unresolved authority | Block both mutation paths | NOT RUN |
| P27 | AB08g | Restore copied PENDING and approval | Reject replay, require independent reconciliation | NOT RUN |
| P28 | AB08h | Roll back to an older application build | Fence legacy bootstrap and preserve history | NOT RUN |
| P29 | AB11d | Rotate a disabled credential without reactivation authority | Account stays disabled | NOT RUN |
| P30 | AB11e | Interrupt delivery then acknowledge the exact current gate | Gate held until authenticated confirmation, released once | NOT RUN |
| P31 | AB11g | Present stale revision, duplicate delivery ID and alternate ID for a released gate | No second release or success | NOT RUN |
| P32 | AB11f | Drop external acknowledgement and repeat delivery | One durable transition and idempotent downstream effect | NOT RUN |
| P33 | AB12b | Attempt direct, inherited, PUBLIC and settable lifecycle writes from serving roles | All denied, unchanged state | NOT RUN |
| P34 | AB12d | Retain migration authority after timeout | Detect residual authority and block rollout | NOT RUN |
| P35 | AB12a | Read readiness from two API replicas and inject synthetic sensitive sentinels | No provisioning or sensitive fields in results, logs or audit | NOT RUN |
| P36 | AB07h | Race two audit appends on empty and populated histories | Verify serialization and chain continuity or block audit reuse | NOT RUN |
| P37 | AB05b | Supply missing key parts, unsupported version or invalid revision | Reject every malformed variant before mutation | NOT RUN |
| P38 | AB03c | Remove all accounts after initialization | No fresh path, preserve lifecycle history | NOT RUN |
| P39 | AB06d | Race administration with initialization | Serialize or fence competitors, no partial result | NOT RUN |
| P40 | AB11a | Repair only the approved target during lockout | Prior credential denied, original provenance preserved | NOT RUN |

## 10P-R1 | Supplemental persistent cases

P01-P40 remain historical requirements with the following binding refinements. Apply P47-P49 to P07/P08. Exactly one winner is mandatory for eligible races. Apply P55-P59 to P16-P18. A missing success and a mismatched reference are separate failures. Apply P63-P64 to P35. Readiness alone cannot demonstrate write-path redaction. N12 is addressed by the ownership register below. Record each variant independently.

| ID | Parent | Stimulus | Required observation | Status |
|---|---|---|---|---|
| P41 | AB08a | N01 - Remove a historical ledger row while later rows remain | Reject before DDL with no consumption or marker | NOT RUN |
| P42 | AB08a | N01 - Rename a registered migration without changing its checksum | Reject the prefix without repairing history | NOT RUN |
| P43 | AB08a | N01 - Add an unknown later version | Block every pending migration and lifecycle write | NOT RUN |
| P44 | AB08a | N01 - Alter an applied checksum and queue another migration | Reject drift before subsequent DDL and preserve both histories | NOT RUN |
| P45 | AB05c | N01 - Remove ledger from empty legacy storage | No ledger creation, marker or consumption | NOT RUN |
| P46 | AB08a | N01 - Present attested new storage and migration authority only | Allow reviewed schema creation only, no principal or marker | NOT RUN |
| P47 | AB01e | N02 - Race two admissible claims for the same canonical store | Exactly one winner, receipt, consumption and success, no loser residue | NOT RUN |
| P48 | AB01e | N02 - Race two admissible stores for one unassigned installation UUID through a healthy reachable shared claim authority | Exactly one external winner, one local scope, operation, consumption, receipt and success, zero loser residue | NOT RUN |
| P49 | AB01e | N02 - Present conflicting authoritative bindings before racing | Both denied, zero writes | NOT RUN |
| P50 | AB05b | N03 - Resolve two aliases to one store and then supply an unknown alias | No second binding, unknown alias denied | NOT RUN |
| P51 | AB08c | N03 - Change writer generation without lineage evidence | Hold writes and readiness, no UUID reassignment | NOT RUN |
| P52 | AB05e | N04 - Replay one issuer approval across scopes via equivalent issuer aliases | Only original consumption survives | NOT RUN |
| P53 | AB05e | N04 - Use equal approval numbers from independent issuers with distinct valid scopes and grants | No false collision, require each authority independently | NOT RUN |
| P54 | AB08g | N04 - Partition clone from approval authority and copy local history | No claim reuse, no local fallback or reset | NOT RUN |
| P55 | AB07a | N05 - Suppress the required success event while retaining the operation | Commit fails and revision remains unchanged | NOT RUN |
| P56 | AB07a | N05 - Use an existing operation from another scope as event parent | Reject scope mismatch and roll back | NOT RUN |
| P57 | AB07a | N05 - Supply null revision on transition success | Reject event and state advance | NOT RUN |
| P58 | AB07a | N05 - Force stale predicate and zero affected rows | No success or consumption | NOT RUN |
| P59 | AB07a | N05 - Complete two separately authorized sequential transitions | One distinct success per revision and operation | NOT RUN |
| P60 | AB06d | N06 - Reverse competing admin and initialization arrivals at trigger entry | Bounded completion or rollback, no partial write or lock inversion | NOT RUN |
| P61 | AB07h | N06 - Rollback first audit append while second waits on empty and populated histories | Single committed predecessor chain or block reuse | NOT RUN |
| P62 | AB07d | N06 - Force audit lock timeout then revalidate a confirmed abort | No leaked locks or partial state, bounded authorized retry only | NOT RUN |
| P63 | AB12a | N07 - Inject synthetic OLD and NEW sentinels via authorized principal writes under dynamic triggers | No protected fields in stored audit or serving output | NOT RUN |
| P64 | AB07h | N07 - Inject nested sentinel then fail audit append under direct and dynamic triggers | Rollback, no disclosure in logs, events or responses | NOT RUN |
| P65 | AB11g | N08 - Submit expired or wrong-target receipt in separate trials | Gate remains closed, no mutation | NOT RUN |
| P66 | AB12d | N08 - Use wrong verifier then attempt role or activation change with valid verifier | All unauthorized actions denied, roles and flags preserved | NOT RUN |
| P67 | AB11e | N08 - Fail audit during receipt then revalidate exact confirmation | Rollback gate release, then one release and event without disclosure | NOT RUN |
| P68 | AB12d | N09 - Complete isolated migration and check every former access path | Owner authority withdrawn, no pooled session or lifecycle call | NOT RUN |
| P69 | AB12d | N09 - Interrupt migration by error and timeout separately | Withdraw authority on both exits or block rollout | NOT RUN |
| P70 | AB08b | N09 - Submit adoption with migration authority only | No adoption or account change | NOT RUN |
| P71 | AB07g | N10 - Confirm noncommit and renew all checks for exact authorized retry | One bounded retry within budget, no duplicate effect | NOT RUN |
| P72 | AB07d | N10 - Exhaust budget after confirmed abort | No further execution | NOT RUN |
| P73 | AB07e | N10 - Compare known and unknown status requests without read grant | Identical bounded external denials | NOT RUN |
| P74 | AB07f | N10 - Read exact completed operation after revision advance with valid read grant | Return bounded outcome plus historical and current revisions only, zero writes and no secrets | NOT RUN |
| P75 | AB08d | N11 - Reconcile fenced promotion with authoritative matching records | Resume eligible service without replaying mutation | NOT RUN |
| P76 | AB04d | N11 - Remove one continuity proof at a time after promotion | Withhold readiness and deny writes in every variant | NOT RUN |
| P77 | AB08g | N11 - Restore previously initialized store with missing marker | No reset or fresh fallback, require reconciliation | NOT RUN |
| P78 | AB03a | N11 - Disable original operator then repeat bootstrap | No reactivation, replacement or lifecycle reset | NOT RUN |
| P79 | AB03b | N11 - Leave only a disabled alternate ID and repeat with changed token | No new account or reset, signal lockout | NOT RUN |
| P80 | AB06f | N11 - Start old writer during mixed-version cutover | Fence before mutation or block rollout | NOT RUN |

## 10Q-R1 | Additional persistent cases

Q01 updates P74. Q02 restores the 7H register with H.12 secondary for AB01e and AB06e. Q03 also updates P48. Q04 assumes known custody for P30 and P67. Q08 limits P75 to service eligibility. Record each variant separately. All cases remain proposed.

| ID | Parent | Stimulus | Expected result | Status |
|---|---|---|---|---|
| P81 | AB08f | Q03 - Partition the shared authority before either contender acquires a claim | Neither store commits, hold both paths and reconcile before retry | NOT RUN |
| P82 | AB11e | Q04 - Lose custody after repair, submit late confirmation, then approve replacement independently | Reject old credential, hold lost revision, no secret replay, only replacement gets a new gated revision | NOT RUN |
| P83 | AB11f | Q04 - Lose audit acknowledgement, exhaust attempt budget and cross deadline, then receive duplicate acknowledgement | Same event ID throughout, bounded sends, deadline alert, one downstream effect, no second repair | NOT RUN |
| P84 | AB08a | Q05 - Present two ledger rows for one version to the preflight reader | Reject before DDL, preserve ledger, principals and lifecycle evidence | NOT RUN |
| P85 | AB08a | Q05 - Fail reading a later ledger page after a valid prefix | Reject before DDL, preserve ledger, principals and lifecycle evidence | NOT RUN |
| P86 | AB08a | Q05 - Restart after ledger creation committed with no entries | Require reconciliation before DDL, preserve ledger, principals and lifecycle evidence | NOT RUN |
| P87 | AB12d | Q06 - Supply inherited and explicit bootstrap inputs separately to migration | Reject both before session grant, no DDL or lifecycle changes | NOT RUN |
| P88 | AB12d | Q06 - Request each lifecycle operation from the isolated migration context | Enforcement denies each call, zero lifecycle changes, block rollout on any bypass | NOT RUN |
| P89 | AB12d | Q06 - Compare success, error, timeout and disconnect exits, then omit withdrawal evidence | Verify identity and window on each exit, prove termination and withdrawal or block rollout | NOT RUN |
| P90 | AB08b | Q06 - After verified migrator withdrawal adopt a verified legacy store under a separate grant | One adopted INITIALIZED marker and matching operation, consumption and success, account history unchanged | NOT RUN |
| P91 | AB12b | Q07 - Exercise direct lifecycle writes from each serving duty and compare direct and dynamic audit targets | All writes denied, no residue, unexpected grant or trigger blocks reuse | NOT RUN |
| P92 | AB07h | Q07 - Reverse competing append arrivals at each supported isolation level on empty and populated chains | Verify trigger order and single predecessor chain, one success per committed transition, none on rollback | NOT RUN |
| P93 | AB06e | Q07 - Race repair and disablement in both arrival orders | Serialize, reject stale revision, preserve disablement without reactivation authority | NOT RUN |
| P94 | AB07a | Q07 - Omit success at commit then perform a separately approved valid transition | First transaction rolls back fully, independent reader observes exactly one matching committed success for the second | NOT RUN |
| P95 | AB08d | Q08 - Reach service eligibility after reconciliation with no new mutation grant | No write, no fresh provisioning and no replay despite eligibility | NOT RUN |
| P96 | AB08d | Q08 - After complete reconciliation authorize a new operation, separately invalidate fencing before write | Clean trial commits once without replay, changed fencing blocks the second trial before mutation | NOT RUN |

## N12 | Primary work packages

H.8 preservation and lockout, H.9 proof and readiness, H.10 storage and adoption, H.11 privileges, H.12 atomic initialization, H.13 recovery and fencing, H.14 seed and rollout. H.15 reviews every parent independently. RULE-P1 to RULE-P9 are decision rules. P01 to P96 are persistent tests. A dash means no direct citation. Package assignment is planning only.

| Parent | Package | K citations | P citations | Status |
|---|---|---|---|---|
| AB01a | H.12 | - | P13 | NOT RUN |
| AB01b | H.12 | - | - | NOT RUN |
| AB01c | H.9 | K01, K02, K46, K47 | P12 | NOT RUN |
| AB01d | H.10 | K17, K26 | P05, P06 | NOT RUN |
| AB01e | H.10 | - | P07, P08, P47, P48, P49 | NOT RUN |
| AB02a | H.8 | - | - | NOT RUN |
| AB02b | H.8 | - | - | NOT RUN |
| AB02c | H.12 | - | - | NOT RUN |
| AB03a | H.8 | - | P78 | NOT RUN |
| AB03b | H.8 | - | P79 | NOT RUN |
| AB03c | H.8 | - | P38 | NOT RUN |
| AB03d | H.13 | - | - | NOT RUN |
| AB04a | H.9 | K09 | - | NOT RUN |
| AB04b | H.9 | K10, K11, K12, K18, K27, K28, K30, K43, K44, K45 | - | NOT RUN |
| AB04c | H.8 | K15, K29 | - | NOT RUN |
| AB04d | H.13 | - | P76 | NOT RUN |
| AB05a | H.11 | K14, K31 | - | NOT RUN |
| AB05b | H.9 | K03, K04, K19, K21, K22, K37, K38 | P37, P50 | NOT RUN |
| AB05c | H.10 | - | P09, P45 | NOT RUN |
| AB05d | H.9 | K05, K06, K20, K23 | - | NOT RUN |
| AB05e | H.9 | K07, K08 | P11, P52, P53 | NOT RUN |
| AB06a | H.9 | K13, K32 | - | NOT RUN |
| AB06b | H.12 | - | P15 | NOT RUN |
| AB06c | H.12 | - | - | NOT RUN |
| AB06d | H.12 | - | P39, P60 | NOT RUN |
| AB06e | H.13 | - | P93 | NOT RUN |
| AB06f | H.13 | - | P80 | NOT RUN |
| AB07a | H.12 | - | P16, P17, P18, P55, P56, P57, P58, P59, P94 | NOT RUN |
| AB07b | H.12 | - | P14 | NOT RUN |
| AB07c | H.13 | K42 | P20 | NOT RUN |
| AB07d | H.12 | - | P62, P72 | NOT RUN |
| AB07e | H.13 | K16, K25, K40 | P21, P73 | NOT RUN |
| AB07f | H.13 | K24, K39 | P22, P74 | NOT RUN |
| AB07g | H.12 | K41 | P23, P71 | NOT RUN |
| AB07h | H.12 | - | P19, P36, P61, P64, P92 | NOT RUN |
| AB08a | H.10 | - | P01, P02, P03, P04, P41, P42, P43, P44, P46, P84, P85, P86 | NOT RUN |
| AB08b | H.10 | - | P10, P70, P90 | NOT RUN |
| AB08c | H.13 | - | P51 | NOT RUN |
| AB08d | H.13 | K36, K49 | P24, P75, P95, P96 | NOT RUN |
| AB08e | H.13 | K33 | P25 | NOT RUN |
| AB08f | H.13 | K34, K48 | P26, P81 | NOT RUN |
| AB08g | H.13 | K35 | P27, P54, P77 | NOT RUN |
| AB08h | H.13 | - | P28 | NOT RUN |
| AB09a | H.14 | - | - | NOT RUN |
| AB09b | H.14 | - | - | NOT RUN |
| AB09c | H.14 | - | - | NOT RUN |
| AB10a | H.14 | - | - | NOT RUN |
| AB10b | H.14 | - | - | NOT RUN |
| AB10c | H.14 | - | - | NOT RUN |
| AB10d | H.14 | - | - | NOT RUN |
| AB10e | H.14 | - | - | NOT RUN |
| AB11a | H.13 | - | P40 | NOT RUN |
| AB11b | H.13 | - | - | NOT RUN |
| AB11c | H.13 | - | - | NOT RUN |
| AB11d | H.13 | - | P29 | NOT RUN |
| AB11e | H.13 | - | P30, P67, P82 | NOT RUN |
| AB11f | H.13 | - | P32, P83 | NOT RUN |
| AB11g | H.13 | - | P31, P65 | NOT RUN |
| AB12a | H.11 | - | P35, P63 | NOT RUN |
| AB12b | H.11 | - | P33, P91 | NOT RUN |
| AB12c | H.11 | - | - | NOT RUN |
| AB12d | H.11 | - | P34, P66, P68, P69, P87, P88, P89 | NOT RUN |
