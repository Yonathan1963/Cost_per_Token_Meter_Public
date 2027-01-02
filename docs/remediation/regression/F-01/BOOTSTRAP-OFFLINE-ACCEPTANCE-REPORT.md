# Bootstrap offline acceptance report

**Draft for review. F-01 remains open. ADR-003-F is proposed. No rollout or activation.**

Baseline commit `699c97419a1d5705fe4c1f1f00f99af2badb2495`. The 18 candidate files are identified by their separate manifest. They are outside this baseline commit.

## Decision and scope

The offline decisions matched their synthetic expectations. All 62 acceptance subcases remain NOT RUN. The model cannot establish the identity of a live caller, serialize writers, consume an approval, deliver a credential or verify a deployment.

| Review unit | Model pass | Partial | Policy open | Total |
|---|---:|---:|---:|---:|
| Variants | 57 | 191 | 3 | 251 |
| Families | 15 | 32 | 2 | 49 |

The assessment retains the 9U.8 grades. A separate checklist checked variant IDs, expectations, family counts and citations. Grades reflect reviewer judgments. Only 18 acceptance subcases have direct citations. The other 44 have no direct K citation. A citation never changes acceptance status.

## Evidence and limits

| Review | Result | Boundary |
|---|---|---|
| 9U.3 | 136 matched, 34 blocked | Typed provisioning baseline |
| 9U.4-R1 | 170 matched | P decisions after offline input mapping |
| 9U.5 | 622 controls including 256 priority masks | Both paths share the final evaluator |
| 9U.6 | 99 probes plus 200 controls | Sequential replica snapshots and synthetic L08 output only |
| 9U.7 | 34 variants plus 72 controls | Supplied deployment, read, abort and pending facts |
| 9U.8 | 280 assignments across 251 distinct variants | 29 repeated assignments |
| 9U.9 | 33 supplemental controls in each order | No live service or storage |

## Supplemental review

- K08 held the marker absent. Verified prior initialization returned P3, missing or unknown prior history returned P4, and a clean scope returned advisory P9. This isolates the predicate without proving historical storage facts.
- K16 returned P8 for a used approval and P7 after expiry. Neither classifier called the watched lookup, projection, retry or initialization entry points. A separate retry check returned STOP in both cases. Missing read authority denied access. Live orchestration remains untested.
- Status controls varied the expected issuer and supplied issuer independently. They also covered origin, distinct read approval, duty, authentication, policy, expiry, scope, changed inputs and record verification. Read access alone did not authorize disclosure of an unrelated or unverified record. External timing and data access remain untested.
- Nine priority controls combined earlier and later failures. The typed and raw paths agreed. Duplicated early checks P1 through P7 remain a maintenance risk. Preserve differential checks when either path changes.
- The worker checked selected audit events, console output and watched Python calls. These checks do not prove complete absence of side effects in a running application.

## Open decisions and integration work

K15 and K29 require a decision on lockout readiness, alert ownership and escalation. HTTP compatibility, deployment limits, issuer trust, clock and revocation sources remain open. No policy is ratified by these tests.

| Package | Evidence still required |
|---|---|
| H.10 | Durable markers, storage identity, migration ledger and adoption |
| H.11 | Effective grants, distinct service identities and binding provenance |
| H.12 | Atomic initialization, concurrency, retries and audit rollback |
| H.13 | Recovery, delivery, independent receipts, restore and writer fencing |
| H.14 | API responses, logs, readiness, seed, demo and rollout controls |
| H.15 | Independent acceptance of all 62 subcases |

## Integrity references

The archive hashes identify external evidence. Trace hashes identify ordered observations. Neither substitutes for runtime proof.

| Review | Trace SHA256 | Archive SHA256 |
|---|---|---|
| 9U.3 | `a1d60aeac07694efd41063ffa72a8585a8446e62084a76129970f993438ead97` | `d381aee2bc981a9a860c0acc3ec67cdc4917cb80b51abfabbd3260c55c11e4f2` |
| 9U.4-R1 | `623afa9b35f3ce6dd45d04f79665f1ba1a3f0d431eda2938793b02f86f1a6639` | `93b1076d47cea70946ba5b5b21f4246f417dab148dc1f15fc83884a4b9747460` |
| 9U.5 | `1e5b37e896890cdd6bb1852a2ce329a84c987aeb62912588f1b5e4e78423908d` | `837c3f50ce0b1d05b1fed6c741d095c76dc658dd7cc9e0e6a6f4072235721c54` |
| 9U.6 | `970b0002094f0ff84107b05fbc709ba5d326fc4247453701d8c483ab5ee3a3d6` | `4666b6288199c30771ff22b06f1c5800bf2f8bb9d08d2b7f3a664b7ea912f383` |
| 9U.7 | `008ff9b7732c5a7644fff7646fbc8665b172a236047671c1fa66af92cc9bc71c` | `12b6c1edf407c53f692307672623d476b8b3430d6e61f4cf716a664269683435` |

- Candidate manifest `a1657e94db72b4eb7df0332648628cea97782be69e03d234c37f277340ed74ac`
- Coverage `afd189e9aa67c08f35db807b84e25e8d70ba88648d8a098663f95a29efdceaa0`
- Supplemental trace `94bc50fc2aab899ebf01865352a18369f1a229a731e5d504cc6cedcbb385e0d8`
- coverage.json `5f723a72eeae07d0f56857f29aeab407b77965350fda2b8825409e02894dd65f`
- coverage.md `5909c328a2a188a18a388c1f67f643c52b8e8d5c256bd51021ff3d459f8e864a`

## Repository references

- [BOOTSTRAP-DECISION-CONTRACT.md](../../BOOTSTRAP-DECISION-CONTRACT.md)
- [BOOTSTRAP-LIFECYCLE-DESIGN.md](../../BOOTSTRAP-LIFECYCLE-DESIGN.md)
- [ADR-003-F-bootstrap-lifecycle-and-recovery.md](../../decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md)
- [BOOTSTRAP-ACCEPTANCE-MATRIX.md](BOOTSTRAP-ACCEPTANCE-MATRIX.md)
- [BOOTSTRAP-BASELINE-REPORT.md](BOOTSTRAP-BASELINE-REPORT.md)
- [BOOTSTRAP-DECISION-ORACLE.json](BOOTSTRAP-DECISION-ORACLE.json)
- [BOOTSTRAP-DECISION-ORACLE.md](BOOTSTRAP-DECISION-ORACLE.md)
- [BOOTSTRAP-DECISION-TEST-PLAN.md](BOOTSTRAP-DECISION-TEST-PLAN.md)
