# Bootstrap seed, demo and rollout acceptance matrix

PROPOSED | F-01 OPEN | 4C.15H.14M | All D and AB cases NOT RUN

Use the [rollout design](../../BOOTSTRAP-SEED-DEMO-AND-ROLLOUT-DESIGN.md)
and [parent matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md). D identifiers are local
to this matrix. Cite the document and ID together. Earlier Compose duty
identifiers are unrelated. One row can require several independent trials.

## Fixture and decision rules

Start with isolated synthetic data, known target, compatible versions, a
single fenced writer, current scoped approvals and an independent observer.
Use a verified existing installation unless the stimulus requires a fresh
scope, adoption or invalid history. Vary only the intended prerequisite.
For each failure run a matched healthy control. Require positive progress
within bounds on the healthy path. An unmet stimulus is INCONCLUSIVE.
Unsupported profiles stay NOT RUN. Never treat missing evidence as success.

For every AB10a-c row run Compose and Helm with waiting enabled and disabled.
Use separate fixtures for install and upgrade where applicable. D52-D55 each use the stated operation and wait mode only.
D56-D59 and D100-D103 each require install and upgrade with and without waiting.
D99 covers install and upgrade without waiting. D120 is waiting install and D121 waiting upgrade.
Run D86-D87 and D114-D118 separately for G4 catalog and G5 demo data.
D119 checks the migration exclusion. D122-D126 extend D11 and D75-D76.
Repeat routing and credential checks for D94 in a contained demo-off fixture without reopening demo access. AB10e requires both platforms. Include
missing-secret and deadline trials independently. Track deployment controller
waiting separately from the client flag. Record actual tool version and
invocation profile. Split variants into separate evidence records. Block
acceptance if any required variant remains unverified.

For AB02 and AB09 inspect the complete before and after snapshot from the
design, including roles, credential equality, flags, initialization evidence,
revisions, issuance and gate state. Require zero unauthorized write attempts
as well as zero unauthorized effects. Check ordered independent observations
of gate completion, job exits, new workload start, readiness, traffic and
first background write. A completed prerequisite must precede its dependent.
Use per-attempt attribution and global counts. Test both arrival orders for
races. No release on ambiguity. A denied run must preserve prior commits.
After G6, require G7a readiness and G7b isolated probes before G7c traffic
and background effects. Apply 14N.20 disclosure checks to every variant.

Bind limits and retry policy before trials. With a trusted synthetic clock,
test just before, at and after each exclusive deadline, holding other limits
valid. Test separate authority expiry. Verify each replica and all effective
bindings without exporting values. For access tests include positive and
negative controls. Record only opaque trial IDs, authorized bounded outcomes,
timing, counts and protected evidence references. Do not copy secret-bearing
payloads into results. H.15 decides acceptance independently.

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D01 | AB02a | Restart API with one active operator and no bootstrap binding | Preserve snapshot and permitted login with zero account write attempts | NOT RUN |
| D02 | AB02a | Start two replicas simultaneously against verified existing state | Both observe same revision, neither initializes | NOT RUN |
| D03 | AB02a | Roll a healthy replica with the existing credential already rotated | Only current credential works, no issuance event | NOT RUN |
| D04 | AB02a | Supply inherited bootstrap binding to API with active operator | Reject admission before API start even if value is empty | NOT RUN |
| D05 | AB02a | Reconnect after lifecycle projection becomes unavailable | Withhold readiness and preserve account state | NOT RUN |
| D06 | AB02a | Start with unverified old image that can implicitly bootstrap | Exclude image even with passing healthcheck | NOT RUN |
| D07 | AB02b | Restart with one active and one disabled operator | Active login succeeds, disabled login fails, exact snapshot preserved | NOT RUN |
| D08 | AB02b | Swap mixed account enumeration order during scale-out | Same authorization outcomes and zero account writes | NOT RUN |
| D09 | AB02b | Disable last active operator before restart under separate authority | Preserve post-disable snapshot, no substitute or automatic recovery | NOT RUN |
| D10 | AB02b | Present conflicting lifecycle history with mixed inventory | Hold startup without resetting either account | NOT RUN |
| D11 | AB02b | Simulate stale cache for disabled account during restart | Deny disabled access across replicas, retain active control | NOT RUN |
| D12 | AB02b | Attempt startup with an override adding a bootstrap secret to one replica | Block affected release, no implicit account changes | NOT RUN |
| D13 | AB09a | Apply approved catalog batch on verified initialized scope | Exact approved rows and one durable completion, zero identity effects | NOT RUN |
| D14 | AB09a | Repeat identical completed catalog operation | Zero row changes and no duplicate completion | NOT RUN |
| D15 | AB09a | Submit different content under completed catalog version | Reject conflict and preserve completed batch | NOT RUN |
| D16 | AB09a | Race identical approved catalog jobs under the same version | One committed batch, follower has no additional writes | NOT RUN |
| D17 | AB09a | Introduce a conflicting local catalog override | Preserve override and withhold completion | NOT RUN |
| D18 | AB09a | Remove a row after recorded catalog success in isolated drift fixture | Require reconciliation, no silent refill | NOT RUN |
| D19 | AB09a | Grant indirect account write capability to catalog identity in invalid privilege fixture | Deny admission even if job would not exercise it | NOT RUN |
| D20 | AB09b | Repeat demo data job with disabled demo identity | Retain disabled flag and credential, deny login | NOT RUN |
| D21 | AB09b | Import demo identity list colliding with an existing real ID | Refuse provisioning before account effects | NOT RUN |
| D22 | AB09b | Repeat demo meter and usage batch for same approved interval | No duplicate samples or usage and no account writes | NOT RUN |
| D23 | AB09b | Repeat demo seed after explicit credential rotation | No reset or gate release, old credential still denied | NOT RUN |
| D24 | AB09b | Attempt demo seed with every operator disabled | No replacement or activation, escalate lockout independently | NOT RUN |
| D25 | AB09b | Supply extra account through unapproved demo inventory | Reject changed set, preserve all original identities | NOT RUN |
| D26 | AB09c | Fail catalog after first write before completion record | Rollback full batch, preserve migration and identity, block serving | NOT RUN |
| D27 | AB09c | Fail the catalog completion record inside the outer transaction | Rollback data and completion, record independent failure | NOT RUN |
| D28 | AB09c | Lose reply after successful catalog commit | Hold until verified outcome, no duplicate batch | NOT RUN |
| D29 | AB09c | Fail demo batch after catalog success | Preserve catalog and initialization, no partial demo batch or release | NOT RUN |
| D30 | AB09c | Present successful archived seed exit after current seed failure | Block dependent startup despite stale success | NOT RUN |
| D31 | AB09c | Resume proven abort with fresh authority and available slot | Repeat only failed batch, one completion before dependants | NOT RUN |
| D32 | AB09c | Reconnect after timeout with unresolved writer | No automatic retry, fence and independently reconcile | NOT RUN |
| D33 | AB10a | Select explicit isolated demo using approved fresh scope | During G7b approved isolated login succeeds, no bootstrap token in serving workloads | NOT RUN |
| D34 | AB10a | Request demo using shared production storage | Refuse at admission, no demo provisioning | NOT RUN |
| D35 | AB10a | Share network despite distinct volumes and demo label | Block until independent isolation proven | NOT RUN |
| D36 | AB10a | Supply isolated demo flag without separate provisioning authority | No new account and no serving release | NOT RUN |
| D37 | AB10a | Interrupt out-of-band delivery before confirmed receipt | Credential stays gated and demo release blocked | NOT RUN |
| D38 | AB10a | Inspect approved simulator after demo API health | Ingest scope only, no database or bootstrap binding | NOT RUN |
| D39 | AB10a | Use local quickstart with missing initialization approval | Stop before initialization and disclose no credential | NOT RUN |
| D40 | AB10b | Omit demo selection on a fresh regular installation | No demo accounts, credentials, samples or simulator | NOT RUN |
| D41 | AB10b | Disable demo after a verified isolated run | Stop producers, revoke demo access separately, preserve history | NOT RUN |
| D42 | AB10b | Reuse previously valid demo session after confirmed containment | Deny access before regular traffic | NOT RUN |
| D43 | AB10b | Inject demo secret through inherited serving configuration while demo off | Reject release and expose no secret | NOT RUN |
| D44 | AB10b | Attempt automatic conversion of restored demo storage to regular deployment | Hold for reviewed binding, no deletion or automatic adoption | NOT RUN |
| D45 | AB10c | Upgrade with pre-rotated credential and verified handoff | Current login retained, predecessor denied, zero resets | NOT RUN |
| D46 | AB10c | Change secret reference without approved credential rotation | Reject inconsistent binding, preserve credential revision | NOT RUN |
| D47 | AB10c | Rotate with independent authorization before upgrade while delivery is pending | Withhold release and preserve closed gate | NOT RUN |
| D48 | AB10c | Keep old writer session open during mixed-version upgrade | Fence before migration or stop rollout | NOT RUN |
| D49 | AB10c | Roll back to incompatible implicit-bootstrap image | Block fallback and preserve current evidence and secrets | NOT RUN |
| D50 | AB10c | Roll back to independently verified compatible build | Revalidate all gates, no account mutation or credential downgrade | NOT RUN |
| D51 | AB10c | Change generation during migration handover | Stop stale writer, reconcile any uncertain commit before resuming | NOT RUN |
| D52 | AB10d | Delay prerequisite on Helm install with waiting enabled | No serving release until explicit success, then bounded progress | NOT RUN |
| D53 | AB10d | Delay prerequisite on Helm install without waiting | Submission alone grants no start, verify completion before release | NOT RUN |
| D54 | AB10d | Delay prerequisite during Helm upgrade with waiting enabled | Old writer fenced, no premature admission or cycle | NOT RUN |
| D55 | AB10d | Delay prerequisite during Helm upgrade without waiting | Independent controller observes successful exits before new serving release | NOT RUN |
| D56 | AB10d | Model a prerequisite hook waiting for its own dependent API | Reject dependency cycle before submission | NOT RUN |
| D57 | AB10d | Assign equal hook weights to dependent prerequisite jobs | Require explicit ordering evidence or reject | NOT RUN |
| D58 | AB10d | Restart controller after submission but before observing job outcome | No redispatch until independently reconciled, retain budget | NOT RUN |
| D59 | AB10d | Fail readiness on one newly admitted replica | Withhold traffic and background writes, no automatic repair | NOT RUN |
| D60 | AB10e | Remove prerequisite secret before migration | Stop before dispatch, no dependent launch or secret output | NOT RUN |
| D61 | AB10e | Remove current secret after job success but before release | Recheck fails, no stale binding or dependent launch | NOT RUN |
| D62 | AB10e | Reach job deadline while lock remains held | No new dispatch, reconcile in-flight effects and block dependants | NOT RUN |
| D63 | AB10e | Omit one mandatory timing limit on otherwise valid profile | Reject G0 without applying fallback defaults | NOT RUN |
| D64 | AB10e | Return late success after controller timeout | No automatic release, verify outcome and fresh approval first | NOT RUN |
| D65 | AB10e | Resume after restored secret with expired approval | Deny resume even with successful prior exit | NOT RUN |
| D66 | AB10e | Resume with current approval after independently confirmed failed prerequisite | Run first unmet gate only, verify remaining gates before release | NOT RUN |
| D67 | AB10e | Inject secret and exception sentinels in failed job | No sentinel in exported diagnostics, notes, errors or status | NOT RUN |

## 14N-R1 | Additional trials under the same fixture rules

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D68 | AB02a | Drop observer coverage between replica start and final snapshot | INCONCLUSIVE despite equal snapshots, no admission | NOT RUN |
| D69 | AB02a | Exercise a rejected account write in an isolated observer calibration | Observer records one attempt and zero effects before the clean D01 trial | NOT RUN |
| D70 | AB02a | Verify explicit absence through source, merged spec and process template | Clean binding check passes for each path, other gates still required | NOT RUN |
| D71 | AB02a | Set an empty direct bootstrap key independently on each path | Reject before the affected process starts | NOT RUN |
| D72 | AB02a | Inherit a nonempty key from a shared template independently per path | Reject each launch without printing values | NOT RUN |
| D73 | AB02a | Leave binding provenance unresolved with apparent absence | Hold affected release before dispatch | NOT RUN |
| D74 | AB02a | Override only one replica or one job invocation in an otherwise clean release | Reject entire candidate, no partial admission | NOT RUN |
| D75 | AB02b | Prime a positive entry then disable its identity while one replica misses invalidation | Stale replica excluded, denied reuse even before acknowledgement | NOT RUN |
| D76 | AB02b | Join a fresh replica after disablement and retry a prior session | Require fresh revision, deny disabled identity and permit active control under valid policy | NOT RUN |
| D77 | AB02b | Use an empty legacy store as contrast to the mixed inventory after last disable | Hold legacy target for adoption, zero issuance in both fixtures | NOT RUN |
| D78 | AB09a | Race approved and altered content under the same catalog key | Only approved content can commit, one completion and zero altered effects in either order | NOT RUN |
| D79 | AB09a | Race two authorized operation IDs with identical approved content | One global completion, distinct loser denied with no edits or second success | NOT RUN |
| D80 | AB09a | Upgrade with one approved addition and one approved field replacement | Exactly one insert and one field change, one new completion and all unrelated values preserved | NOT RUN |
| D81 | AB09a | Repeat the version upgrade with an intervening local override on the replacement | No insertion or completion, preserve override and previous version | NOT RUN |
| D82 | AB09b | Replay completed identity provisioning after one demo identity is disabled | No credential issuance, delivery or accepted receipt, unchanged disabled state | NOT RUN |
| D83 | AB09b | Run only the data job against that disabled identity with a pending receipt | No principal attempts, receipt consumption or gate change | NOT RUN |
| D84 | AB09c | Force confirmed abort at outer commit after staging completion | No durable batch or completion, bounded retry only after claim settlement and revalidation | NOT RUN |
| D85 | AB09c | Lose outer commit outcome with contradictory observer history | HOLD even after timeout, no replay or dependent launch | NOT RUN |
| D86 | AB09c | Confirm durable commit then fail job exit without substitution authority | Preserve completion, gate closed and no redispatch | NOT RUN |
| D87 | AB09c | Authorize substitution after failed exit with independently verified commit | Require matching successful verifier exit and fresh gate checks, one original completion | NOT RUN |
| D88 | AB10a | Present restored demo storage with valid labels and otherwise current approval | Reject restored target before provisioning | NOT RUN |
| D89 | AB10a | Probe approved non-operator identity for normal and privileged access separately | Permit scoped action and deny privileged action without state changes | NOT RUN |
| D90 | AB10c | Submit a receipt for a different operation after approved rotation | Both generations denied, gate closed and no receipt accepted | NOT RUN |
| D91 | AB10c | Replay a superseded delivery receipt against current rotation | Retain current closed gate and revision, no successful handoff | NOT RUN |
| D92 | AB10c | Complete approved rotation with matching receipt then repeat confirmation | Only enabled successor works, predecessor denied and exactly one receipt effect | NOT RUN |
| D93 | AB10b | Inspect clean demo-off configuration for leftover references without resolved values | Reject any reference including empty or unresolved injection | NOT RUN |
| D94 | AB10b | Inspect contained historical demo after removal of all bindings | Retain history, deny existing sessions and prior credentials, no producer or storage reuse | NOT RUN |
| D95 | AB10a | Inject synthetic encoded credential into rendered notes in an isolated negative fixture | Detect disclosure, block release and export only a bounded finding | NOT RUN |
| D96 | AB10a | Omit job log capture during a successful isolated demo installation | INCONCLUSIVE for disclosure despite clean captured surfaces | NOT RUN |
| D97 | AB10a | Return healthy readiness everywhere but deny the permitted isolated login | G7a passes, G7b fails, G7c withheld and no writes | NOT RUN |
| D98 | AB10a | Allow a forbidden access probe despite successful permitted login | G7b fails, isolate release before public access | NOT RUN |
| D99 | AB10d | Return early from non-waiting client while prerequisite evidence is pending | For install and upgrade record early return separately, no dependent launch until verified | NOT RUN |
| D100 | AB10d | Make migration require a secret whose producer waits for serving readiness | Reject indirect cycle before submission | NOT RUN |
| D101 | AB10d | Provide secret independently before migration with identical remaining edges | Acyclic control reaches admission within the agreed limits | NOT RUN |
| D102 | AB10d | Pause between G7a and G7b with approved demo and enforced quiescence | Observe starts separately, zero leases, ingestion, dispatches and writes before G7c | NOT RUN |
| D103 | AB10d | Remove simulator suppression capability while G7b remains pending | No simulator start before G7c, first ingest requires current release permit | NOT RUN |
| D104 | AB10c | Run a compatible mixed build pair through writer transfer | One writer generation at each boundary, no reset and verified forward progress | NOT RUN |
| D105 | AB10c | Attempt stale commit after generation transfer in isolated trial | Independent history proves zero stale effects or release stays blocked | NOT RUN |
| D106 | AB10c | Request incompatible rollback after successful migration and aborted seed | Deny start, retain newer ledger, no automatic downgrade | NOT RUN |
| D107 | AB10c | Select compatible rollback after successful migration with G4 still unmet | No traffic or dependent launch until verified G4 and all later checks | NOT RUN |
| D108 | AB10e | Race two replacement controllers for the final authorized attempt | Exactly one debit and at most one dispatch, loser cannot reset budget | NOT RUN |
| D109 | AB10e | Lose trusted time while waiting for the release lock | No dispatch after wait, hold until trustworthy revalidation | NOT RUN |
| D110 | AB10e | Withdraw approval during a wait with valid time and remaining budget | Refuse dispatch despite available slot and successful prior checks | NOT RUN |
| D111 | AB10e | Revoke a still-resolvable secret version while prerequisites wait | Refuse stale version before dispatch even if readable | NOT RUN |
| D112 | AB10e | Restore the same revoked reference with current deployment approval | Remain blocked until an independently authorized current version exists | NOT RUN |
| D113 | AB10e | Resume with approved replacement version then encounter a second missing prerequisite | Verify first repair, stop at second gate without skipping it or replaying committed work | NOT RUN |

## 14O-R1 | Additional trials under the same evidence rules

### O01 | D114-D119 | Catalog and demo batch exit

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D114 | AB09c | Expire verifier evidence before a new admission decision | Block the gate despite earlier verifier success, keep failed exit | NOT RUN |
| D115 | AB09c | Change one verifier binding at a time after a confirmed commit | Reject every mismatch and preserve one original completion | NOT RUN |
| D116 | AB09c | Fail the independent verifier after it observes matching evidence | Keep dependants blocked and record both failures | NOT RUN |
| D117 | AB09c | Use the executor or a verifier with indirect write authority | Deny each variant before accepting any attestation | NOT RUN |
| D118 | AB09c | Remove policy approval or incident authorization separately | Deny either omission even with a successful independent exit | NOT RUN |
| D119 | AB09c | Offer a successful substitute for a failed migration exit | G2 stays blocked and neither migration nor seed is dispatched | NOT RUN |

### O02 | D120-D121 | Helm control trials

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D120 | AB10d | Delay the same prerequisite as D99 during a waiting Helm install | Prove bounded progress only after verified completion, no early admission | NOT RUN |
| D121 | AB10d | Delay the same prerequisite as D99 during a waiting Helm upgrade | Fence obsolete writer and observe independent completion before serving | NOT RUN |

### O03 | D122-D126 | Routing and authentication evidence

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D122 | AB02b | Exclude a stale replica and exercise the ordinary router | No route to excluded replica, no credential verdict inferred | NOT RUN |
| D123 | AB02b | Probe excluded reachable replica with invalidated session and valid control | Require explicit denial at current revision and permitted control, no public route | NOT RUN |
| D124 | AB02b | Replay a disabled identity credential on fresh stateless requests | Old credential denied and enabled control permitted on each reachable replica | NOT RUN |
| D125 | AB02b | Break the isolated probe route while routing exclusion still holds | Authentication INCONCLUSIVE, no re-entry or denial credit | NOT RUN |
| D126 | AB02b | Restore replica with fresh revision after cache eviction | Require both access decisions and fresh G7 checks before re-entry | NOT RUN |

### O04 | D127-D130 | Admission and withdrawal

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D127 | AB10a | Drive all approved producers with distinct synthetic work after healthy G7c | Observe each first permitted effect strictly after admission within bounds, with independent counts | NOT RUN |
| D128 | AB10a | Revoke generation during verified productive operation | Deny stale traffic, leases, writes and ingest after the fence across all producers | NOT RUN |
| D129 | AB10a | Transfer generation with one queued and one in-flight item per producer | Quarantine queued items, reconcile each active attempt and verify no stale commit or duplicate | NOT RUN |
| D130 | AB10a | Reopen after full gate validation under successor generation | Only fresh permits progress, old permits denied and no implicit backlog replay | NOT RUN |

### O05 | D131-D136 | Budget across takeover

| ID | Parent | Stimulus | Required observation | Status |
| --- | --- | --- | --- | --- |
| D131 | AB10e | Lose trusted time immediately before debit | No charge and no dispatch | NOT RUN |
| D132 | AB10e | Withdraw authority immediately before debit | No charge despite available slot, no dispatch | NOT RUN |
| D133 | AB10e | Lose trusted time after durable debit before dispatch | One persistent debit and zero dispatches through takeover | NOT RUN |
| D134 | AB10e | Withdraw authority after durable debit before dispatch | Retain charge, fence predecessor and refuse late dispatch | NOT RUN |
| D135 | AB10e | Lose debit acknowledgement and replace controller | Hold until independent resolution, verify both committed and absent debit branches, no duplicate | NOT RUN |
| D136 | AB10e | Lose dispatch acknowledgement after final slot and change controller | One debit, no redispatch, reconcile accepted operation or continue HOLD | NOT RUN |
