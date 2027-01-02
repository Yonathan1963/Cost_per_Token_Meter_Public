# Recovery and reconciliation acceptance matrix

PROPOSED | F-01 OPEN | All R cases and 62 AB subcases NOT RUN

Use the [design](../../BOOTSTRAP-RECOVERY-AND-RECONCILIATION-DESIGN.md)
and [parent matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md). Each row is an independent
future trial. Start with a verified INITIALIZED scope, one existing target,
current exact grant, trusted time, single fenced writer and healthy evidence
channels unless overridden. For replay start with an independently committed
binding. For receipt tests start with a committed rotation and closed gate.
For retry tests establish definitive abort and settlement unless varied.

Capture before and after scope, account IDs, disabled flags, revisions, gate,
claim, consumption, operation and event counts without recording secrets.
Denial adds zero account, transition, approval consumption or success effects.
Only authorized refusal, incident, budget and claim-disposition records may
survive. HOLD forbids new mutation and requires independent outcome evidence.
For races test both arrival orders at every supported isolation level, with
finite waits, per-operation attribution and global counts. Compare complete
external denials including status, headers and body under fixed correlation
controls. Record clock, limits, writer generation and independent evidence
sources before each trial. Missing evidence cannot earn a pass.

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| R01 | AB03d | All operators disabled, request new ID with rotation approval | Refuse creation, preserve exact ID set and all flags | NOT RUN |
| R02 | AB03d | Request deletion and recreation under the same ID while locked out | Refuse both actions, preserve original account history | NOT RUN |
| R03 | AB03d | Claim delivery failure authorizes a substitute operator | Deny substitution and retain the closed gate | NOT RUN |
| R04 | AB04d | Lose the authoritative projection during primary switch | Withhold readiness, zero API bootstrap calls | NOT RUN |
| R05 | AB04d | Restore projection before sole writer is verified | Remain unready until both checks agree | NOT RUN |
| R06 | AB06e | Disable wins while rotation waits on the same target | Reject stale rotation and preserve disablement | NOT RUN |
| R07 | AB06e | Rotation commits first, disable retries with current revision | Disable persists through later valid receipt | NOT RUN |
| R08 | AB06e | Replay old reactivation after a newer disable | Reject revision mismatch, no activation | NOT RUN |
| R09 | AB06f | Start legacy writer before cutover fence completes | Block new writer and stop rollout | NOT RUN |
| R10 | AB06f | Retain an old writable connection after traffic switch | Require demonstrated exclusion before admission | NOT RUN |
| R11 | AB07c | Disconnect immediately after outer commit | Resolve committed evidence, no second mutation | NOT RUN |
| R12 | AB07c | Lose reply while original transaction remains in flight | HOLD, no second attempt or claim release | NOT RUN |
| R13 | AB07c | Prove abort but leave external claim unsettled | No retry until independent settlement | NOT RUN |
| R14 | AB07c | Settle abort and race two replicas for last retry slot | At most one eligible reservation, revalidate before execution | NOT RUN |
| R15 | AB07c | Lose trusted time while waiting for retry lock | Stop retry, preserve budget debit and verify disposition | NOT RUN |
| R16 | AB07e | Expire execution grant after lost reply with valid lookup right | Deny execution, return bounded status only | NOT RUN |
| R17 | AB07e | Repeat expired request without lookup authority | Opaque denial identical for known and unknown operations | NOT RUN |
| R18 | AB07e | Reach retry deadline during scope wait after confirmed abort | Reject before write and retain attempt debit | NOT RUN |
| R19 | AB07f | Advance scope after committed repair and request exact status | Report historical and current revisions separately | NOT RUN |
| R20 | AB07f | Reuse operation ID with changed destination after revision advance | Reject mutation and mismatched lookup without disclosure | NOT RUN |
| R21 | AB07f | Replay identical old mutation after a later credential rotation | Preserve newer gate and credential revision | NOT RUN |
| R22 | AB08c | Restore stale history into otherwise empty storage | Block fresh initialization and recovery | NOT RUN |
| R23 | AB08c | Present conflicting independent and local operation histories | Quarantine until independently resolved | NOT RUN |
| R24 | AB08c | Reconcile consistent history without a current recovery grant | Release only the history hold, deny mutation | NOT RUN |
| R25 | AB08d | Switch primary during commit with missing independent confirmation | HOLD even if local success exists | NOT RUN |
| R26 | AB08d | Recover agreeing commit proof and event with gate still closed | Recognize one success, require separate delivery proof | NOT RUN |
| R27 | AB08d | Promote after confirmed abort without a new generation binding | Reject old authority, no automatic retry | NOT RUN |
| R28 | AB08e | Promote a replica missing an acknowledged event | Quarantine and withhold readiness, deny replay | NOT RUN |
| R29 | AB08e | Promote a replica missing an acknowledged delivery receipt | Block use and further rotation pending reconciliation | NOT RUN |
| R30 | AB08f | Keep old primary writable during partition | Block both mutation paths and require independent fencing | NOT RUN |
| R31 | AB08f | Present conflicting writer generations with matching local scope | Deny both claims despite matching scope | NOT RUN |
| R32 | AB08f | Prove former writer exclusion and complete history after partition | Permit fresh assessment only, no automatic repair | NOT RUN |
| R33 | AB08g | Clone PENDING with copied approval | Reject copied proof, require reviewed binding | NOT RUN |
| R34 | AB08g | Restore INITIALIZED with an older credential revision | Deny old credential and quarantine until reconciliation | NOT RUN |
| R35 | AB08h | Roll back to a build unaware of delivery gates | Block traffic and writes, preserve gate | NOT RUN |
| R36 | AB08h | Restart historical API bootstrap against initialized scope | Block fallback and preserve initialization evidence | NOT RUN |
| R37 | AB11a | Rotate one selected disabled account during total lockout | One rotation, old credential denied, new gated, all flags preserved | NOT RUN |
| R38 | AB11a | Use predecessor through a warm cache after rotation | Deny cached access and prove prior session invalidation | NOT RUN |
| R39 | AB11a | Complete authorized handoff then separately approve reactivation | Only selected flag clears, preserve original success history | NOT RUN |
| R40 | AB11a | Rotate an active target with unrelated tenant bindings | Preserve ID, roles and tenant bindings, gate new access | NOT RUN |
| R41 | AB11b | Omit approval during total lockout | Refuse with correlated denial | NOT RUN |
| R42 | AB11b | Submit approval exactly at exclusive expiry | Deny expired authority | NOT RUN |
| R43 | AB11b | Change target while preserving operation ID | Deny changed binding and preserve both accounts | NOT RUN |
| R44 | AB11b | Replay a consumed approval under a new operation | No second consumption or transition | NOT RUN |
| R45 | AB11b | Withdraw executor authority during lock wait | Revalidation fails before write | NOT RUN |
| R46 | AB11b | Lose withdrawal ordering at final decision | Block commit or HOLD if outcome uncertain | NOT RUN |
| R47 | AB11b | Substitute approval issuer namespace | Reject before any status disclosure | NOT RUN |
| R48 | AB11c | Fail after credential update before event append | Rollback complete repair, independent failure evidence | NOT RUN |
| R49 | AB11c | Omit success event at outer commit validation | Abort all transition effects | NOT RUN |
| R50 | AB11c | Exceed revision range on otherwise valid repair | No wrap or partial update | NOT RUN |
| R51 | AB11c | Remove durable refusal channel before admission | Deny work and signal independent incident | NOT RUN |
| R52 | AB11c | Race distinct repairs on same expected revision | One winner, loser contributes zero transitions | NOT RUN |
| R53 | AB11d | Attempt activation with rotation authority only | Refuse and correlate denial, preserve disabled flag | NOT RUN |
| R54 | AB11d | Request activation before receipt with valid reactivation grant | Deny while gated, no consumption | NOT RUN |
| R55 | AB11d | Combine rotation and reactivation in one call | Reject combined action without partial effects | NOT RUN |
| R56 | AB11e | Interrupt custody after rotation commit | Old credential denied, new gated, no secret replay | NOT RUN |
| R57 | AB11e | Replace uncertain delivery under a newly approved rotation | Supersede old gate, invalidate late confirmation | NOT RUN |
| R58 | AB11e | Lose delivery response with known verified custody | Use authorized status only, no secret resend | NOT RUN |
| R59 | AB11f | Drop external audit acknowledgement after commit | Redeliver same event ID only, receiver deduplicates | NOT RUN |
| R60 | AB11f | Exhaust audit redelivery budget | Alert and preserve one repair success | NOT RUN |
| R61 | AB11f | Inject exception sentinel in a failed repair | No exception text, secret or digest in evidence or response | NOT RUN |
| R62 | AB11g | Present stale receipt then current authenticated receipt | Only current gate releases once, disabled flag persists | NOT RUN |
| R63 | AB11g | Race two identical confirmations | One release and one confirmation event | NOT RUN |
| R64 | AB11g | Substitute recipient while preserving delivery ID | Reject mismatched custody and preserve gate | NOT RUN |
| R65 | AB11g | Fail confirmation event after provisional release | Rollback release, retain original repair success | NOT RUN |
| R66 | AB11g | Use recovery executor as receipt verifier | Deny combined authority and retain gate | NOT RUN |
| R67 | AB11b | Present valid issuer and executor with wrong duty | Reject before admission | NOT RUN |
| R68 | AB11b | Substitute effective executor under the correct duty | No grant use or repair | NOT RUN |
| R69 | AB11b | Withdraw issuer trust while executor remains valid | Refuse and correlate denial | NOT RUN |
| R70 | AB11b | Omit current revocation evidence alone | Fail closed before claim | NOT RUN |
| R71 | AB11b | Order withdrawal immediately before fenced commit | Confirmed abort with zero effects | NOT RUN |
| R72 | AB11b | Order withdrawal after confirmed commit | Retain success and block new exercise | NOT RUN |
| R73 | AB11b | Lose independent ordering record during commit | HOLD without redispatch | NOT RUN |
| R74 | AB11a | Rotate A at s=7 and c=4 with unrelated B | A reaches 8 and 5, B unchanged, one gate and reference | NOT RUN |
| R75 | AB11c | Exhaust only scope revision capacity | No credential change or success | NOT RUN |
| R76 | AB11c | Exhaust only credential revision capacity | No scope advance or success | NOT RUN |
| R77 | AB11d | Start disabled with verified open gate and rotation-only grant | Reject activation specifically for missing authority | NOT RUN |
| R78 | AB11d | Start disabled with valid activation approval but closed gate | Refuse without consuming approval | NOT RUN |
| R79 | AB11a | Probe disabled account before and after independently approved activation following receipt | Denied then permitted, scope advances once, same credential revision | NOT RUN |
| R80 | AB03d | With all IDs disabled and rotation-only grant request substitute after unresolved delivery | Exact account and gate equality, correlated refusal | NOT RUN |
| R81 | AB03d | Attempt to assign another existing disabled ID as replacement under rotation-only authority | Preserve both identities and every flag | NOT RUN |
| R82 | AB06e | Commit rotation before stale disable, then submit newly authorized disable | Stale attempt contributes zero, current disable persists after confirmation | NOT RUN |
| R83 | AB06e | Commit disable before queued rotation in each approved isolation profile | No stale success, prove lock release independently | NOT RUN |
| R84 | AB11c | Race same-revision repairs with reversed arrival order and no injected faults | One global success and consumption, zero loser effects | NOT RUN |
| R85 | AB07c | Repeat exact committed repair after reply loss without status authority | No mutation or disclosure | NOT RUN |
| R86 | AB07f | Change immutable recipient on committed binding after scope advance | Deny changed replay and keep current gate | NOT RUN |
| R87 | AB11b | Race two operations for same issuer and approval ID with one exact binding | Only exact binding can consume once, no loser transition | NOT RUN |
| R88 | AB07c | Show unused local approval while independent claim remains outstanding | No retry or release from local absence | NOT RUN |
| R89 | AB11a | Exercise previously allowed session immediately after rotation | Session denied before refresh | NOT RUN |
| R90 | AB11a | Repeat previously allowed predecessor request at second warm replica before eviction | Reject even with warm cache | NOT RUN |
| R91 | AB11a | Reauthenticate predecessor through cold replica after allowed pre-control | Deny old credential independently of session | NOT RUN |
| R92 | AB11a | Isolate warm replica from invalidation evidence after successful pre-control | Deny cached access while evidence unavailable | NOT RUN |
| R93 | AB11a | Use new credential on active permitted account before and after exact confirmation | Gate alone denies then same action succeeds | NOT RUN |
| R94 | AB11g | Repeat matching confirmation with disabled account and valid custody | One release but access stays denied | NOT RUN |
| R95 | AB11g | Confirm exactly at receipt expiry with otherwise correct bindings | No consumption, release or event | NOT RUN |
| R96 | AB11g | Fail between receipt consumption and gate release | All three effects roll back, prior success retained | NOT RUN |
| R97 | AB11g | Attempt confirmation through indirectly settable conflicting recovery duty | Deny before gate access | NOT RUN |
| R98 | AB11g | Confirm current gate through independent verifier at validity start | One consumption, release and event together | NOT RUN |
| R99 | AB11g | Change only receipt issuer to untrusted namespace | Current gate stays closed | NOT RUN |
| R100 | AB11g | Substitute another operation under same target and revision | No confirmation or consumption | NOT RUN |
| R101 | AB11g | Reuse consumed receipt against a later gate after second rotation | Later gate remains closed, original count unchanged | NOT RUN |
| R102 | AB11g | Send exact receipt again after completed release | Zero additional effects | NOT RUN |
| R103 | AB11e | Submit late receipt after custody uncertainty before replacement commit | Do not release or permit use | NOT RUN |
| R104 | AB11e | Lose acknowledgement after independently confirmed release and custody | Authorized lookup only, no resend | NOT RUN |
| R105 | AB11e | Race custody loss with verifier and lose ordering evidence | Block access, reconcile before disposition | NOT RUN |
| R106 | AB11c | Lose refusal channel after admission before controllable commit | Abort repair and record separate incident with evidence gap | NOT RUN |
| R107 | AB11c | Lose refusal channel after independently proven rollback | No false refusal evidence, preserve incident and zero effects | NOT RUN |
| R108 | AB11c | Omit delivery reference while attempting otherwise valid repair | Abort entire rotation including event | NOT RUN |
| R109 | AB11f | Drop first audit send before receiver persistence and accept second | Same ID and content, one durable receiver record | NOT RUN |
| R110 | AB11f | Persist first audit send then lose reply and accept duplicate | One deduplicated record, no credential delivery | NOT RUN |
| R111 | AB11f | Let both audit attempts fail before ten-second cutoff | No third attempt, alert and retain repair | NOT RUN |
| R112 | AB06f | Advance generation during a legacy write at the commit boundary | Fence stale generation, independently verify disposition | NOT RUN |
| R113 | AB06f | Verify exclusion of old sessions and legacy jobs before clean cutover | Only current writer eligible after all evidence agrees | NOT RUN |
| R114 | AB08f | Partition writers with one prior transaction outstanding | Observe both admissions denied, prior result independently unresolved | NOT RUN |
| R115 | AB08d | Confirm pre-switch commit after exclusion and history convergence | Preserve one outcome and no redispatch | NOT RUN |
| R116 | AB08e | Promote without one previously acknowledged transition while former writer is fenced | Remain quarantined despite successful exclusion | NOT RUN |
| R117 | AB08c | Restore into reviewed new binding with reconciled history and positive exclusion | Permit reassessment only, no initialization | NOT RUN |
| R118 | AB08g | Present copied grant after otherwise successful clone review | Reject old grant despite new generation | NOT RUN |
| R119 | AB08h | Attempt downgrade with one pending gate and acknowledged history | Prevent traffic and preserve exact gate and history | NOT RUN |
| R120 | AB07e | Query committed, in-flight and absent IDs without lookup right after grant expiry | Identical opaque responses, zero mutations | NOT RUN |
| R121 | AB07f | Authorize exact historical query after two subsequent transitions | Only bounded outcome and two distinct revisions | NOT RUN |
| R122 | AB07c | Authorize exact in-flight lookup with no confirmed result revision | Bounded pending outcome, explicit unavailable historical revision, no retry | NOT RUN |
| R123 | AB07c | Lose trusted time before slot reservation on settled retry | Budget unchanged, no dispatch | NOT RUN |
| R124 | AB07c | Lose trusted time after final debit before dispatch | Debit retained, no dispatch | NOT RUN |
| R125 | AB07c | Race two revalidated contenders for remaining slot at second 5 with no faults | Exactly one reservation and one dispatch, no duplicate effect | NOT RUN |
| R126 | AB07e | Reach second 10 during wait after debit with expired grant | Stop without refund or mutation | NOT RUN |
| R127 | AB08c | Contradict only independent deployment history | Keep HOLD despite local agreement | NOT RUN |
| R128 | AB08d | Contradict only claim disposition after promotion | No release or repeat repair | NOT RUN |
| R129 | AB08e | Omit only previously confirmed receipt from promoted history | Quarantine until receipt reconciled | NOT RUN |
| R130 | AB08f | Resolve all discrepancies then change generation on reconnect | Recheck fails, no writer admission | NOT RUN |
| R131 | AB08c | Reconnect after complete resolution with advanced scope revision | Reject stale repair despite released history hold | NOT RUN |
| R132 | AB11c | Force read committed loser to wait before its authoritative read in both orders | Locked reread sees winner revision, stale refusal and independently observed release | NOT RUN |
| R133 | AB11c | Establish repeatable read loser snapshot before winning scope change | Force conflicting update, confirm abort and fresh winner observation | NOT RUN |
| R134 | AB11c | Force serializable loser update on older snapshot after winner commits | Confirm serialization abort of controlled loser and one global transition | NOT RUN |
| R135 | AB11c | Remove second arrival barrier from otherwise clean race | Mark missing conflict INCONCLUSIVE even with one success | NOT RUN |
| R136 | AB11c | Attempt race under an unapproved profile | Block admission, mark unsupported trial unexecuted | NOT RUN |
| R137 | AB06e | Separate stale disable from newly approved disable after rotation | Zero stale effects, two valid transitions with distinct revisions and approvals | NOT RUN |
| R138 | AB07c | Confirm award to A before releasing equally bound admitted B at claim barrier | Two arrivals, one award to A, one dispatch and one local success | NOT RUN |
| R139 | AB07c | Confirm award to B before releasing equally bound admitted A on a clean operation | B wins, A has no dispatch or transition, two debits retained | NOT RUN |
| R140 | AB07c | Return cached claim result to follower without a dispatch right | No second award, no follower dispatch or consumption | NOT RUN |
| R141 | AB07c | Lose external award response before local dispatch | HOLD until independent claim resolution, local absence proves nothing | NOT RUN |
| R142 | AB07c | Simulate two external awards but one local commit in invalid history | Fail exclusivity despite one local success and quarantine | NOT RUN |
| R143 | AB07c | Abort sole claim winner after both slots charged and independently settle | No local consumption and no remaining retry even after settlement | NOT RUN |
| R144 | AB07c | Release both valid attempts simultaneously after recording two authority arrivals | Either winner permitted, require one award, one dispatch and one local success | NOT RUN |
| R145 | AB11e | Order custody loss before verifier decision without replacement | Immediately block confirmation and subsequent duplicates | NOT RUN |
| R146 | AB11e | Confirm release then prove later custody loss with session active | Contain issuance and terminate access, preserve original event and receipt | NOT RUN |
| R147 | AB11e | Attempt predecessor use on warm replica isolated during post-release loss | Exclude replica until invalidation proven, deny cached use | NOT RUN |
| R148 | AB11g | Repeat exact consumed receipt after later containment | No reopening or second consumption, incident remains | NOT RUN |
| R149 | AB11e | Lose independent order of loss and confirmed-release evidence | Deny use and replacement during HOLD, preserve both records | NOT RUN |
| R150 | AB11e | Approve new rotation after resolved post-release compromise | New revision and closed gate, compromised issuance remains unusable | NOT RUN |
| R151 | AB11f | Accept second audit send at 9999 ms after first acknowledgement loss with successful second acknowledgement | Same event only, one receiver record and no exhaustion alert | NOT RUN |
| R152 | AB11f | Attempt second audit send at 10000 ms with one slot left | Reject at exclusive boundary, one alert, no second send | NOT RUN |
| R153 | AB11f | Resume delivery worker at 10001 ms with one slot left | No dispatch, one deadline incident despite remaining budget | NOT RUN |
| R154 | AB11f | Receive verified late acknowledgement after deadline alert | Settle same event without new send, preserve incident and repair count | NOT RUN |
| R155 | AB06f | Keep unsupported legacy session live before admission in isolated unsafe fixture | Stop cutover, require actual exclusion before reassessment | NOT RUN |
| R156 | AB08f | Invalidate supported generation before commit and independently confirm abort | No stale effect, confirm release and settlement before reconsideration | NOT RUN |
| R157 | AB08f | Lose ordering evidence between supported commit and fence change | HOLD both paths without declaring abort | NOT RUN |
| R158 | AB08f | Inject history proving supported writer committed after fence invalidation | Record safety failure, preserve history and quarantine both paths | NOT RUN |
| R159 | AB08d | Independently prove supported commit preceded generation change | Retain original success, reconcile new writer without redispatch | NOT RUN |
| R160 | AB07e | Deny lookup without authority for committed, unresolved, absent and changed bindings | No record fetch and identical complete opaque responses | NOT RUN |
| R161 | AB07f | Use granted reader with mismatched immutable recipient on known record | Same full denial as absent operation, no existence disclosure | NOT RUN |
| R162 | AB07f | Compare exact authorized committed results at historical 8 with current 8 then 10 | Only outcome and revision pairs 8/8 and 8/10 | NOT RUN |
| R163 | AB07c | Resolve exact authorized unresolved record with historical unknown and current 9 | Only unresolved outcome, explicit unknown and 9 | NOT RUN |
| R164 | AB07c | Remove verified current revision from otherwise authorized unresolved lookup | Opaque denial, no partial projection | NOT RUN |
| R165 | AB07f | Supply committed record with historical result unknown | Reject with same denial as invalid binding | NOT RUN |
| R166 | AB07f | Vary historical result below expected then above current on exact lookup | Both yield opaque denial without revision leak | NOT RUN |
| R167 | AB07e | Offer recovery target to current provision and initialization lookup model | Deny unsupported purpose without fallback | NOT RUN |
| R168 | AB07g | Wait from 9500 ms and acquire uncontested authority at 9999 ms with valid grant | Only remaining millisecond available, revalidate again before commit | NOT RUN |
| R169 | AB07g | Acquire at 10000 ms with grant valid through second twenty and slot available | Deadline denial alone, no new dispatch | NOT RUN |
| R170 | AB07g | Attempt allocation at 10001 ms with valid grant and spare slot | Reject before charging, no dispatch | NOT RUN |
| R171 | AB07e | Expire only grant at 5000 ms with time and one slot remaining | Authority denial alone, no mutation | NOT RUN |
| R172 | AB07g | Exhaust only attempt slots at second five before requesting another attempt | Budget denial alone, retain previous charges | NOT RUN |
| R173 | AB07e | Align expiry and deadline with exhausted slots at second ten | Authority primary internally, record all causes, no new work | NOT RUN |
| R174 | AB07g | Delay first allocation by three seconds after prechecks with stable grant | Window starts at allocation, no reset on reconnect | NOT RUN |
| R175 | AB07c | Lose allocation reply before dispatch and verify charged unused right | Use same attempt once if still valid, no extra debit | NOT RUN |
| R176 | AB07c | Lose reply after accepted dispatch with unresolved transaction | Never redispatch, reconcile prior effect under HOLD | NOT RUN |
| R177 | AB07g | Lose trusted time between dispatch and final order check | Block controllable commit, HOLD any uncertain result | NOT RUN |
