# Bootstrap baseline and gap analysis for F-01

4C.15H.8O · Historical analysis · F-01 OPEN · ADR-003-F PROPOSED

**A successful readiness response did not establish that bootstrap committed.**
In the deferred failure control, the second connection saw zero rows after commit failed.
The extracted readiness function still returned an OK field with schema version 4.
A disabled account also produced an informational log after an insert affected zero rows.
Neither signal can serve as an initialization receipt.

This report compares the legacy behavior at `32493c42775473f7c5ef16b5e819987610cf9507`
with [ADR-003-F](../../decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md),
the [lifecycle design](../../BOOTSTRAP-LIFECYCLE-DESIGN.md) and the
[acceptance matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md).
All 62 proposed subcases remain NOT RUN. No execution or rollout authorization follows.

## What the fixtures establish

7J located calls in API lifespan, migration and seed paths. Execution depends on configuration.
8J used extracted functions with simulated dependencies and 18 fixtures in both orders.
Absent and empty input caused no bootstrap cursor action. The model covered ID conflicts
but omitted token uniqueness and deletion history. Yield only indicated continued startup.

8K identified the isolated regression runner and checked catalog and Docker metadata.
8L ran the original four migrations inside a rollback boundary. Ten fixtures repeated
in reverse with one model discrepancy per set. Counts below describe fixture state before rollback.

| Starting state | Input | Observed outcome | Implication |
|---|---|---|---|
| Empty, then repeat | Same | Insert once, then skip the attempt | No operation ID or approval demonstrated |
| Active, or active plus disabled | Changed | Existing rows retained, no insert | Preservation alone cannot establish replay safety |
| Disabled fixed ID | Same or changed | Zero inserted, one info event, zero active | Lockout persists |
| Disabled other ID | Same | Unique violation 23505, zero active | The ID-only model predicted creation |
| Disabled other ID | Changed | Two rows including one new active operator | Disabled history alone did not prevent creation |
| Prior account deleted | Same or changed | One new active operator | An empty table cannot attest fresh storage |

## Transaction outcomes

8M-R2 exercised extracted lifespan and readiness code with a controlled transaction adapter,
synthetic migration ledger and simulated logging and responses. The first six cases ran
inside the rollback fixture. The last two used top-level commits on simplified tables.

| Case | Outcome | Active operators | Readiness field |
|---|---|---:|---|
| clean | insert-1 info released | 1 | OK |
| select | select-fault 22012 aborted exception | 0 | OK |
| unique | 23505 aborted exception | 0 | OK |
| after | insert-1 22012 aborted exception | 0 | OK |
| abort | insert-1 info AbortCase aborted exception | 0 | OK |
| recovery | insert-1 info released | 1 | OK |
| deferred | insert-1 info commit-start 23505 aborted exception | 0 | OK |
| success | insert-1 info commit-start committed | 1 | OK |

The deferred 23505 was injected through a separate constraint. The reader observed
0 total and 0 active after failure, then 1 total and 1 active after success.
The info call preceded commit. This exercise did not measure HTTP responses or a live deployment.
Lockout in a verified initialized scope requires a separate alert. Unknown or incompatible
state must withhold readiness. A zero count alone cannot distinguish these conditions.

## Controlled contention

8N-R1 used two READ COMMITTED writers, one read-only observer and the extracted seed path
on a simplified principal table. The first writer attempted insertion before the second.
Each scenario ran with both writer assignments and again in reverse order.
The observer checked visibility and queried blocking PIDs for the four waiting scenarios.

| Scenario | Runs | First insert | Second insert or SQLSTATE | Persisted result |
|---|---:|---:|---|---|
| same | 4 | 1 | 0 | first |
| different | 4 | 1 | 0 | first |
| disabled | 4 | 0 | 0 | disabled |
| rollback | 4 | 1 | 1 | second |
| timeout | 4 | 1 | 55P03 | first |

The first committed row survived both token variants in these schedules.
The second attempt inserted after rollback. A 55P03 ended the waiting attempt in
the timeout control. The disabled fixture preserved its original row and had no blocking
assertion. Both writers used the same runner. These schedules establish neither
authorization nor behavior under arbitrary interleavings, failover or multiple API replicas.

The initial 8N harness stopped on a cursor interface error. Only R1 contributes race results.
R1 confirmed schema removal independently, catalog restoration, connection closure and
Docker and Git checks. No database or container access occurred during 8O.

## Decisions still required

| Design area | Gap to close before acceptance |
|---|---|
| 6C, 6D | Verify fresh proof, scope, expiry and first marker. Reconcile legacy history before adoption. |
| 6E | Bind request, revision and authority. Commit principal, marker and event together. Resolve uncertain outcomes before retry. |
| 6F | Verify effective grants, execution owners and per-duty bindings. Isolate owner-equivalent migration rights. |
| 6G | Separate recovery from reactivation. Verify receipt authority, delivery and audit correlation. |
| 6H | Separate compatibility, authoritative lifecycle state and lockout alerts. Test actual serving paths. |
| 6I | Fence old writers, reconcile promotions and restores, and enforce prerequisite order across deployment modes. |
| 6J | Keep authentication cache behavior under separate review. |

## Subcase crosswalk

The 7H work package is the primary assignment. R01 through R03 retain the design review qualifiers.
References indicate related legacy observations only. A dash means no direct baseline exercise.
H.15 requires independent acceptance after integration.

| ID | Control | Work package | Related baseline | Status |
|---|---|---|---|---|
| AB01a | init | H.12 | 8L | NOT RUN |
| AB01b | replay | H.12 | 8L | NOT RUN |
| AB01c | proof | H.9 | - | NOT RUN |
| AB01d | marker | H.10+R03 | - | NOT RUN |
| AB01e | race | H.12+R03 | - | NOT RUN |
| AB02a | preserve | H.8 | 8L | NOT RUN |
| AB02b | preserve | H.8 | 8L | NOT RUN |
| AB02c | replay | H.12 | - | NOT RUN |
| AB03a | lockout | H.8 | 8L, 8N-R1 | NOT RUN |
| AB03b | lockout | H.8 | 8L | NOT RUN |
| AB03c | lockout | H.8 | 8L | NOT RUN |
| AB03d | recovery | H.13 | - | NOT RUN |
| AB04a | ready | H.9 | 8J | NOT RUN |
| AB04b | ready | H.9 | 8M-R2 | NOT RUN |
| AB04c | lockout | H.8 | 8L, 8M-R2 | NOT RUN |
| AB04d | failover | H.13 | - | NOT RUN |
| AB05a | bindings | H.11 | - | NOT RUN |
| AB05b | proof | H.9 | - | NOT RUN |
| AB05c | adoption | H.10+R03 | 8L | NOT RUN |
| AB05d | proof | H.9+R03 | - | NOT RUN |
| AB05e | proof | H.9+R03 | - | NOT RUN |
| AB06a | ready | H.9 | - | NOT RUN |
| AB06b | race | H.12 | 8N-R1 | NOT RUN |
| AB06c | race | H.12 | 8N-R1 | NOT RUN |
| AB06d | race | H.12 | - | NOT RUN |
| AB06e | race | H.12 | - | NOT RUN |
| AB06f | fencing | H.13 | - | NOT RUN |
| AB07a | atomic | H.12 | 8M-R2 | NOT RUN |
| AB07b | atomic | H.12 | 8L | NOT RUN |
| AB07c | reconcile | H.13 | - | NOT RUN |
| AB07d | retry | H.12 | 8N-R1 | NOT RUN |
| AB07e | reconcile | H.13 | - | NOT RUN |
| AB07f | reconcile | H.13 | - | NOT RUN |
| AB07g | retry | H.12 | - | NOT RUN |
| AB07h | atomic | H.12 | - | NOT RUN |
| AB08a | migration | H.10+R02 | - | NOT RUN |
| AB08b | adoption | H.10+R02,R03 | - | NOT RUN |
| AB08c | restore | H.13 | - | NOT RUN |
| AB08d | failover | H.13 | - | NOT RUN |
| AB08e | failover | H.13 | - | NOT RUN |
| AB08f | fencing | H.13 | - | NOT RUN |
| AB08g | restore | H.13 | - | NOT RUN |
| AB08h | fencing | H.13+R02 | - | NOT RUN |
| AB09a | seed | H.14 | - | NOT RUN |
| AB09b | seed | H.14 | - | NOT RUN |
| AB09c | seed | H.14 | - | NOT RUN |
| AB10a | demo | H.14 | - | NOT RUN |
| AB10b | demo | H.14 | - | NOT RUN |
| AB10c | rollout | H.14 | - | NOT RUN |
| AB10d | rollout | H.14 | - | NOT RUN |
| AB10e | rollout | H.14 | - | NOT RUN |
| AB11a | recovery | H.13 | - | NOT RUN |
| AB11b | recovery | H.13 | - | NOT RUN |
| AB11c | recovery | H.13 | - | NOT RUN |
| AB11d | reactivation | H.13+R01 | - | NOT RUN |
| AB11e | delivery | H.13+R01 | - | NOT RUN |
| AB11f | audit | H.13 | - | NOT RUN |
| AB11g | receipt | H.13+R01 | - | NOT RUN |
| AB12a | privilege | H.11 | - | NOT RUN |
| AB12b | privilege | H.11 | - | NOT RUN |
| AB12c | privilege | H.11 | - | NOT RUN |
| AB12d | privilege | H.11+R01,R02 | - | NOT RUN |

## Historical trace fingerprints

These are reported logical trace hashes, not hashes of transcript files.
8O reconstructed the 8N digest from the revision and the first ten rows after comparing
the reverse pass. Earlier values are transcribed from historical output.

| Trace | SHA256 |
|---|---|
| 7J | `2935176e246e7b53672810e771c288a21e155c1e1817c1dc056bdb28b6482fca` |
| 8J | `e386b42bf4bcf61027f40472b6d599ddcea6cd20aff6e6a7648e3f4be7853cc9` |
| 8K | `491777e0881c919b65145e90fc5e792e2b293b7ce5655596a70c3dad6dfbc54d` |
| 8L | `217c6911809801c397a5df19401173ebeb4fa3bc64b74dffa6e5d09b46d0bbaa` |
| 8M | `cf0c8e770df931c6b15d7bf7fa7fddee04cb6659913b2218d043546a2925dbab` |
| 8N | `704fbf401117119b081ed8124cc621b8f28b385f741a99e0ed522ebf710908ea` |
