# Bootstrap implementation gap assessment

PROPOSED | F-01 OPEN | 62 AB NOT RUN | No activation

Source commit `c23283497fce932c3f09f225dec373e7c5dbcddf`. Static observations from 4C.15H.15A and 15B.

- 15A SHA256 `d6d0f40b8a46722d0fce908998730bbc851b8bfbe6015e1ca9526cb16705a85d`
- 15B SHA256 `67f245912e3157f8de157766a3728a9b949a8f2d046368f0caf452d165e6f653`

## Decision

Hold independent acceptance. All 62 requirements have primary references across 631 planning rows (K 49, P 96, V 81, T 92, R 177, D 136). No row earns execution credit here. The first integration review should follow every automatic principal write from startup through transaction exit.

## Evidence limits

The [acceptance matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md) defines the expected outcomes. The [roadmap](../../BOOTSTRAP-IMPLEMENTATION-ROADMAP.md) assigns work by H package. Each entry below is documented, with runtime integration unverified. A dash means the static search found no candidate. It cannot establish absence of implementation or tests.

22 subcases have candidate test locations, including five broad Compose leads for AB10. The other 40 need manual discovery. Only 18 have primary K references. A topic or shared call site may match multiple families. In particular K01, K26, K36 and K38 share a provisioning lead at line 89. Inspect assertions and fixture differences before assigning credit. Historical offline results do not establish adapter behavior.

## Source observations and remaining risks

- API lifespan calls bootstrap before yield and handles an exception. Compare startup with a failed transaction and a healthy readiness query separately. Yield alone cannot establish successful initialization.
- CLI migration and seed both reach bootstrap. Trace demo setup separately. The seed helper's principal ID conflict handling cannot establish an authorized replay or rule out a token collision.
- The reviewed decision modules expose advisory checks. Verify callers, durable enforcement and withdrawal under lock independently. Text scans of migrations 0001 through 0004 cannot attest to deployed constraints or grants.
- Keep AB04c lockout policy and alert ownership open. G4/G5 verifier exceptions require explicit approval. Treat missing independent observations as inconclusive.

## How to read the evidence (15D-R1)

This assessment retains the 15C register. The independent 15D search adds review priorities without changing primary assignments. The five 15D findings below use review labels, separate from the D-series rollout cases.

### D01. Shared requirements across split rows

- AB03a, AB03b and AB03c each require two independent starts with the same and changed token relative to the original credential. Restore the same starting history before each trial. Compare IDs, disabled flags, credential revisions, lifecycle history and attempted writes. Require a lockout signal and rejection of stray bindings. AB03d separately tests replacement under rotation authority.
- AB10a, AB10b and AB10c each require Compose and Helm profiles. Record prerequisite completion, access outcomes, secret absence from serving manifests and readiness ordering for each. Exercise waiting and non-waiting clients for supported operations. AB10d explicitly pairs Helm install and upgrade with each wait mode. AB10e independently removes a required secret and exceeds a deadline in both systems. Preserve the gate on failure and revalidate it on resume. An unsupported profile needs explicit review and cannot earn a pass by omission.

### D02. Search evidence and limits

All 62 are DOCUMENTED. Classification below records the best search lead available in this review. A stronger claim requires the evidence in the roadmap.

- 22 had earlier leads. For the 17 with a non-Compose lead, CALL_CANDIDATE means at least one linked test contains a tracked call. A call may address only a neighboring behavior. Inspect the input, asserted effect and failure branch. For AB10a through AB10e, the same eight Compose leads include six with tracked calls. Keep these as shared topic leads only. They give no Helm or per-profile assurance.
- For the remaining 40, 15D scanned 786 Python test definitions under tests at the pinned commit. It compared family keywords with function and call names and checked for the subcase identifier in those names. 31 have KEYWORD_CANDIDATE evidence only. Counts repeat within a family and must never be added as distinct tests. Bodies of assertions, parametrized values and external harnesses require separate inspection.
- Nine have no match under that search. Prioritize AB06b through AB06f and AB08a, AB08b, AB08c and AB08h for fixture, helper and integration review before proposing new code. No hit is evidence about the search only.

The last column counts earlier leads containing tracked calls out of earlier leads, or matching definitions in the wider search. These populations are separate.

| Subcase | Lead classification | Search counts |
| --- | --- | --- |
| `AB01a` | KEYWORD_CANDIDATE | 8 name matches |
| `AB01b` | KEYWORD_CANDIDATE | 8 name matches |
| `AB01c` | CALL_CANDIDATE | 5 of 5 leads |
| `AB01d` | CALL_CANDIDATE | 2 of 2 leads |
| `AB01e` | KEYWORD_CANDIDATE | 8 name matches |
| `AB02a` | KEYWORD_CANDIDATE | 11 name matches |
| `AB02b` | KEYWORD_CANDIDATE | 11 name matches |
| `AB02c` | KEYWORD_CANDIDATE | 11 name matches |
| `AB03a` | KEYWORD_CANDIDATE | 10 name matches |
| `AB03b` | KEYWORD_CANDIDATE | 10 name matches |
| `AB03c` | KEYWORD_CANDIDATE | 10 name matches |
| `AB03d` | KEYWORD_CANDIDATE | 10 name matches |
| `AB04a` | CALL_CANDIDATE | 1 of 1 leads |
| `AB04b` | CALL_CANDIDATE | 7 of 8 leads |
| `AB04c` | KEYWORD_CANDIDATE | 5 name matches |
| `AB04d` | KEYWORD_CANDIDATE | 5 name matches |
| `AB05a` | CALL_CANDIDATE | 8 of 10 leads |
| `AB05b` | CALL_CANDIDATE | 11 of 11 leads |
| `AB05c` | KEYWORD_CANDIDATE | 2 name matches |
| `AB05d` | CALL_CANDIDATE | 5 of 5 leads |
| `AB05e` | CALL_CANDIDATE | 3 of 3 leads |
| `AB06a` | CALL_CANDIDATE | 1 of 1 leads |
| `AB06b` | DOCUMENTED only | 0 name matches |
| `AB06c` | DOCUMENTED only | 0 name matches |
| `AB06d` | DOCUMENTED only | 0 name matches |
| `AB06e` | DOCUMENTED only | 0 name matches |
| `AB06f` | DOCUMENTED only | 0 name matches |
| `AB07a` | KEYWORD_CANDIDATE | 27 name matches |
| `AB07b` | KEYWORD_CANDIDATE | 27 name matches |
| `AB07c` | CALL_CANDIDATE | 2 of 2 leads |
| `AB07d` | KEYWORD_CANDIDATE | 27 name matches |
| `AB07e` | CALL_CANDIDATE | 4 of 4 leads |
| `AB07f` | CALL_CANDIDATE | 3 of 3 leads |
| `AB07g` | CALL_CANDIDATE | 3 of 3 leads |
| `AB07h` | KEYWORD_CANDIDATE | 27 name matches |
| `AB08a` | DOCUMENTED only | 0 name matches |
| `AB08b` | DOCUMENTED only | 0 name matches |
| `AB08c` | DOCUMENTED only | 0 name matches |
| `AB08d` | CALL_CANDIDATE | 2 of 2 leads |
| `AB08e` | CALL_CANDIDATE | 1 of 1 leads |
| `AB08f` | CALL_CANDIDATE | 1 of 1 leads |
| `AB08g` | CALL_CANDIDATE | 2 of 2 leads |
| `AB08h` | DOCUMENTED only | 0 name matches |
| `AB09a` | KEYWORD_CANDIDATE | 1 name matches |
| `AB09b` | KEYWORD_CANDIDATE | 1 name matches |
| `AB09c` | KEYWORD_CANDIDATE | 1 name matches |
| `AB10a` | Shared Compose topic | 6 of 8 leads |
| `AB10b` | Shared Compose topic | 6 of 8 leads |
| `AB10c` | Shared Compose topic | 6 of 8 leads |
| `AB10d` | Shared Compose topic | 6 of 8 leads |
| `AB10e` | Shared Compose topic | 6 of 8 leads |
| `AB11a` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11b` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11c` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11d` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11e` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11f` | KEYWORD_CANDIDATE | 18 name matches |
| `AB11g` | KEYWORD_CANDIDATE | 18 name matches |
| `AB12a` | KEYWORD_CANDIDATE | 6 name matches |
| `AB12b` | KEYWORD_CANDIDATE | 6 name matches |
| `AB12c` | KEYWORD_CANDIDATE | 6 name matches |
| `AB12d` | KEYWORD_CANDIDATE | 6 name matches |

### D03. Evidence outside the source entry points

AB06f requires the release owner to identify both writer generations and the fencing boundary. The storage owner must demonstrate rejection of a former writer attempting a late commit. An independent observer compares the durable history, queued effects and winner counts across the boundary. Include a failed fence with zero new admissions. A readiness result cannot substitute for these observations.

AB08h requires the migration owner to preserve the newer ledger, marker and operation history. The release owner must demonstrate denial of an incompatible prior image and prevent stale jobs from restarting. An independent reviewer compares durable snapshots and attempt records before and after the rollback attempt. Missing history or uncertainty about an old writer blocks admission.

## Requirement register

Source paths are relative to the repository. Test leads use topic@line from 15B. Primary IDs identify the planned trials. The evidence column states the outstanding check for the specified stimulus.

### AB01

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB01a | H.12 | Attested fresh PENDING, authorized init. | one atomic winner, revision, receipt and event | src/ctm/bootstrap_initialization.py | - | P13, T01, T02, T41, T42, T43, T44, T71, T72, T73, T74, T85, V33, V51 | NOT RUN |
| AB01b | H.12 | Repeat same request. | durable replay binding, no second mutation | src/ctm/bootstrap_initialization.py, src/ctm/bootstrap_status.py | - | T03, T04, T05, T52, T53 | NOT RUN |
| AB01c | H.9 | Absent or expired approval on fresh target. | distinct current grants and denial without writes | src/ctm/bootstrap_initialization.py, src/ctm/bootstrap_provisioning.py | initialization@131, initialization@170, provisioning@161, provisioning@89, provisioning@93 | K01, K02, K46, K47, P12, T39, T40, T46, T47, T48, T49, V34, V64 | NOT RUN |
| AB01d | H.10 | Present a fresh scope proof and force failure before the marker commit. | serialized first marker and rollback | src/ctm/bootstrap_provisioning.py | provisioning@107, provisioning@225 | K17, K26, P05, P06, V32, V63 | NOT RUN |
| AB01e | H.10 | Race two provisioners for one attested scope. | serialized first marker and rollback | src/ctm/bootstrap_provisioning.py | - | P07, P08, P47, P48, P49 | NOT RUN |

### AB02

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB02a | H.8 | Existing active operator. | identity snapshots, no startup creation or repair | src/ctm/api/main.py, src/ctm/seed.py | - | D01, D02, D03, D04, D05, D06, D68, D69, D70, D71, D72, D73, D74 | NOT RUN |
| AB02b | H.8 | Active plus disabled. | identity snapshots, no startup creation or repair | src/ctm/api/main.py, src/ctm/seed.py | - | D07, D08, D09, D10, D11, D12, D122, D123, D124, D125, D126, D75, D76, D77 | NOT RUN |
| AB02c | H.12 | Replay operation ID with changed inputs. | durable replay binding, no second mutation | src/ctm/bootstrap_initialization.py, src/ctm/bootstrap_status.py | - | T06, T07, T08, T09, T54, T55 | NOT RUN |

### AB03

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB03a | H.8 | Disabled original ID. | identity snapshots, no startup creation or repair | src/ctm/api/main.py, src/ctm/seed.py | - | P78 | NOT RUN |
| AB03b | H.8 | Disabled other ID only. | identity snapshots, no startup creation or repair | src/ctm/api/main.py, src/ctm/seed.py | - | P79 | NOT RUN |
| AB03c | H.8 | No remaining accounts after prior init. Repeat with same and changed token. | identity snapshots, no startup creation or repair | src/ctm/api/main.py, src/ctm/seed.py | - | P38 | NOT RUN |
| AB03d | H.13 | Request a replacement operator during lockout using a rotation grant. | separate repair grant and disabled-state preservation | src/ctm/api/main.py, src/ctm/seed.py | - | R01, R02, R03, R80, R81 | NOT RUN |

### AB04

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB04a | H.9 | Initialized API with no bootstrap token. | replica readiness, independent writer history, no startup writes | src/ctm/bootstrap_readiness.py, src/ctm/api/main.py | readiness@65 | K09 | NOT RUN |
| AB04b | H.9 | Missing marker, pending state, future version or failed status query. | replica readiness, independent writer history, no startup writes | src/ctm/bootstrap_readiness.py, src/ctm/api/main.py | readiness@103, readiness@108, readiness@117, readiness@51, readiness@56, readiness@65, readiness@77, readiness@86 | K10, K11, K12, K18, K27, K28, K30, K43, K44, K45 | NOT RUN |
| AB04c | H.8 | Initialized but locked out. | lockout policy and independent alert owner | src/ctm/bootstrap_readiness.py | - | K15, K29 | NOT RUN |
| AB04d | H.13 | Lose authoritative status during a primary switch. | replica readiness, independent writer history, no startup writes | src/ctm/bootstrap_readiness.py, src/ctm/api/main.py | - | P76, R04, R05 | NOT RUN |

### AB05

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB05a | H.11 | Stray API secret. | effective absence on every serving replica | src/ctm/bootstrap_deployment.py, docker-compose.yml | deployment@10, deployment@18, compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | K14, K31, V01, V02 | NOT RUN |
| AB05b | H.9 | Wrong scope, revision or login. | independent trusted bindings, time, issuer and revocation | src/ctm/bootstrap_input.py, src/ctm/bootstrap_provisioning.py | input@101, input@106, input@111, input@117, input@124, provisioning@107, provisioning@143, provisioning@176, provisioning@184, provisioning@200, provisioning@210 | K03, K04, K19, K21, K22, K37, K38, P37, P50, V35, V66 | NOT RUN |
| AB05c | H.10 | Empty legacy database without marker. | approved legacy adoption and preserved principals | src/ctm/bootstrap_provisioning.py, src/ctm/migrate.py | - | P09, P45, V36 | NOT RUN |
| AB05d | H.9 | Use proof before its start, at expiry, after revocation or with uncertain time. | independent trusted bindings, time, issuer and revocation | src/ctm/bootstrap_input.py, src/ctm/bootstrap_provisioning.py | input@139, provisioning@107, provisioning@143, provisioning@161, provisioning@184 | K05, K06, K20, K23 | NOT RUN |
| AB05e | H.9 | Transfer an approval to a clone or change issuer, executor or storage identity. | independent trusted bindings, time, issuer and revocation | src/ctm/bootstrap_input.py, src/ctm/bootstrap_provisioning.py | provisioning@176, provisioning@184, provisioning@93 | K07, K08, P11, P52, P53 | NOT RUN |

### AB06

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB06a | H.9 | Two API replicas. | replica readiness, independent writer history, no startup writes | src/ctm/bootstrap_readiness.py, src/ctm/api/main.py | readiness@144 | K13, K32 | NOT RUN |
| AB06b | H.12 | Barrier-synchronized initializers with same operation. | one atomic winner, revision, receipt and event | src/ctm/bootstrap_initialization.py | - | P15, T10, T11, T56, T57 | NOT RUN |
| AB06c | H.12 | Distinct operations and IDs. | one atomic winner, revision, receipt and event | src/ctm/bootstrap_initialization.py | - | T12, T13, T14, T15, T58, T59, T62, T64, T82 | NOT RUN |
| AB06d | H.12 | Concurrent admin mutation. | serialized concurrent administrator and lifecycle actions | src/ctm/api/main.py, src/ctm/db.py | - | P39, P60, T16, T17, T18, T60, T61, T63, T86 | NOT RUN |
| AB06e | H.13 | Race recovery with disablement of the same target. | serialized concurrent administrator and lifecycle actions | src/ctm/api/main.py, src/ctm/db.py | - | P93, R06, R07, R08, R137, R82, R83, V76 | NOT RUN |
| AB06f | H.13 | Start a legacy writer during cutover with mixed versions. | old writer excluded through commit | src/ctm/bootstrap_readiness.py | - | P80, R09, R10, R112, R113, R155 | NOT RUN |

### AB07

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB07a | H.12 | Inject failure after insert, audit or state write before commit. | outer transaction, collision and audit rollback | src/ctm/bootstrap_initialization.py, src/ctm/db.py, src/ctm/seed.py | - | P16, P17, P18, P55, P56, P57, P58, P59, P94, T19, T20, T21, T22, T23, T24, T25, T45, T65, T67, T90 | NOT RUN |
| AB07b | H.12 | ID or digest collision. | outer transaction, collision and audit rollback | src/ctm/bootstrap_initialization.py, src/ctm/db.py, src/ctm/seed.py | - | P14, T26, T27, T28 | NOT RUN |
| AB07c | H.13 | Lost commit reply. | separate disclosure authority and durable reconciliation | src/ctm/bootstrap_status.py | provisioning@143, retry@140 | K42, P20, R11, R12, R122, R123, R124, R125, R13, R138, R139, R14, R140, R141, R142, R143, R144, R15, R163, R164, R175, R176, R85, R88, T36, T66, T80, T81, T84, T89, T91, T92 | NOT RUN |
| AB07d | H.12 | Timeout and retry. | confirmed abort, bounded durable attempt budget | src/ctm/bootstrap_retry.py | - | P62, P72, T29, T30, T76, T77, T87, T88 | NOT RUN |
| AB07e | H.13 | Lose the commit reply and let execution authority expire before replay. | separate disclosure authority and durable reconciliation | src/ctm/bootstrap_status.py | provisioning@161, status@117, status@125, status@144 | K16, K25, K40, P21, P73, R120, R126, R16, R160, R167, R17, R171, R173, R18, T37, V46 | NOT RUN |
| AB07f | H.13 | Advance revision after a committed operation, then repeat lookup and mutation. | separate disclosure authority and durable reconciliation | src/ctm/bootstrap_status.py | provisioning@215, status@133, status@153 | K24, K39, P22, P74, R121, R161, R162, R165, R166, R19, R20, R21, R86, T38, T75, V47 | NOT RUN |
| AB07g | H.12 | Lose connection before commit and force a known abort. | confirmed abort, bounded durable attempt budget | src/ctm/bootstrap_retry.py | retry@140, retry@150, retry@183 | K41, P23, P71, R168, R169, R170, R172, R174, R177, T31, T32, T50, T51, T79 | NOT RUN |
| AB07h | H.12 | Fail the durable local audit append or exhaust the retry deadline. | outer transaction, collision and audit rollback | src/ctm/bootstrap_initialization.py, src/ctm/db.py, src/ctm/seed.py | - | P19, P36, P61, P64, P92, T33, T34, T35, T68, T69, T70, T78, T83, V48 | NOT RUN |

### AB08

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB08a | H.10 | Repeated migration. | ledger integrity and rollback compatibility | src/ctm/migrate.py | - | P01, P02, P03, P04, P41, P42, P43, P44, P46, P84, P85, P86 | NOT RUN |
| AB08b | H.10 | Approved legacy adoption. | approved legacy adoption and preserved principals | src/ctm/bootstrap_provisioning.py, src/ctm/migrate.py | - | P10, P70, P90, V37, V65 | NOT RUN |
| AB08c | H.13 | Ambiguous history, stale restore or incompatible rollback. | external continuity and restore evidence | src/ctm/bootstrap_readiness.py, src/ctm/bootstrap_provisioning.py | - | P51, R117, R127, R131, R22, R23, R24 | NOT RUN |
| AB08d | H.13 | Trigger failover during commit with unknown outcome. | external continuity and restore evidence | src/ctm/bootstrap_readiness.py, src/ctm/bootstrap_provisioning.py | provisioning@225, readiness@86 | K36, K49, P24, P75, P95, P96, R115, R128, R159, R25, R26, R27 | NOT RUN |
| AB08e | H.13 | Force promotion of a replica missing an acknowledged event. | old writer excluded through commit | src/ctm/bootstrap_readiness.py | readiness@86 | K33, P25, R116, R129, R28, R29 | NOT RUN |
| AB08f | H.13 | Keep the old primary reachable or simulate conflicting writer evidence. | old writer excluded through commit | src/ctm/bootstrap_readiness.py | readiness@86 | K34, K48, P26, P81, R114, R130, R156, R157, R158, R30, R31, R32, V49 | NOT RUN |
| AB08g | H.13 | Restore a clone with copied PENDING state or a stale revision. | external continuity and restore evidence | src/ctm/bootstrap_readiness.py, src/ctm/bootstrap_provisioning.py | provisioning@176, readiness@86 | K35, P27, P54, P77, R118, R33, R34 | NOT RUN |
| AB08h | H.13 | Roll back to an older build after initialization. | ledger integrity and rollback compatibility | src/ctm/migrate.py | - | P28, R119, R35, R36 | NOT RUN |

### AB09

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB09a | H.14 | Repeat catalog seed. | repeat seed, account preservation and failure propagation | src/ctm/cli.py, src/ctm/seed.py | - | D13, D14, D15, D16, D17, D18, D19, D78, D79, D80, D81 | NOT RUN |
| AB09b | H.14 | Repeat demo seed with existing disabled accounts. | repeat seed, account preservation and failure propagation | src/ctm/cli.py, src/ctm/seed.py | - | D20, D21, D22, D23, D24, D25, D82, D83 | NOT RUN |
| AB09c | H.14 | Inject seed failure. | repeat seed, account preservation and failure propagation | src/ctm/cli.py, src/ctm/seed.py | - | D114, D115, D116, D117, D118, D119, D26, D27, D28, D29, D30, D31, D32, D84, D85, D86, D87 | NOT RUN |

### AB10

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB10a | H.14 | Explicit isolated demo install. | isolated demo, secret lifecycle and upgrade | src/ctm/cli.py, src/ctm/seed.py, docker-compose.yml | compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | D127, D128, D129, D130, D33, D34, D35, D36, D37, D38, D39, D88, D89, D95, D96, D97, D98 | NOT RUN |
| AB10b | H.14 | Demo off. | isolated demo, secret lifecycle and upgrade | src/ctm/cli.py, src/ctm/seed.py, docker-compose.yml | compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | D40, D41, D42, D43, D44, D93, D94 | NOT RUN |
| AB10c | H.14 | Upgrade with rotated secret. Run Compose and Helm variants, including wait mode. | isolated demo, secret lifecycle and upgrade | src/ctm/cli.py, src/ctm/seed.py, docker-compose.yml | compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | D104, D105, D106, D107, D45, D46, D47, D48, D49, D50, D51, D90, D91, D92 | NOT RUN |
| AB10d | H.14 | Run Helm install and upgrade with and without waiting. Delay prerequisites. | effective job order, deadlines and resume | docker-compose.yml | compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | D100, D101, D102, D103, D120, D121, D52, D53, D54, D55, D56, D57, D58, D59, D99 | NOT RUN |
| AB10e | H.14 | Remove a required secret or exceed a job deadline in Compose and Helm. | effective job order, deadlines and resume | docker-compose.yml | compose@45, compose@49, compose@53, compose@59, compose@64, compose@69, compose@81, compose@87 | D108, D109, D110, D111, D112, D113, D131, D132, D133, D134, D135, D136, D60, D61, D62, D63, D64, D65, D66, D67 | NOT RUN |

### AB11

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB11a | H.13 | Authorized recovery during total lockout. | separate repair grant and disabled-state preservation | src/ctm/api/main.py, src/ctm/seed.py | - | P40, R37, R38, R39, R40, R74, R79, R89, R90, R91, R92, R93, V38, V52 | NOT RUN |
| AB11b | H.13 | Missing approval, expired, wrong target or replay. | separate repair grant and disabled-state preservation | src/ctm/api/main.py, src/ctm/seed.py | - | R41, R42, R43, R44, R45, R46, R47, R67, R68, R69, R70, R71, R72, R73, R87, V39 | NOT RUN |
| AB11c | H.13 | Failed repair. | separate repair grant and disabled-state preservation | src/ctm/api/main.py, src/ctm/seed.py | - | R106, R107, R108, R132, R133, R134, R135, R136, R48, R49, R50, R51, R52, R75, R76, R84, V40, V77, V78 | NOT RUN |
| AB11d | H.13 | Request activation of a disabled target without separate reactivation approval. | separate repair grant and disabled-state preservation | src/ctm/api/main.py, src/ctm/seed.py | - | P29, R53, R54, R55, R77, R78, V41, V42 | NOT RUN |
| AB11e | H.13 | Interrupt secure delivery after repair commit. | authenticated handoff, receipt and audit continuity | src/ctm/bootstrap_status.py | - | P30, P67, P82, R103, R104, R105, R145, R146, R147, R149, R150, R56, R57, R58, V43, V70 | NOT RUN |
| AB11f | H.13 | Drop the external audit acknowledgement and retry delivery. | authenticated handoff, receipt and audit continuity | src/ctm/bootstrap_status.py | - | P32, P83, R109, R110, R111, R151, R152, R153, R154, R59, R60, R61, V44, V79 | NOT RUN |
| AB11g | H.13 | Acknowledge delivery for an obsolete revision, then for the approved one. | authenticated handoff, receipt and audit continuity | src/ctm/bootstrap_status.py | - | P31, P65, R100, R101, R102, R148, R62, R63, R64, R65, R66, R94, R95, R96, R97, R98, R99, V45, V53, V67, V68, V69 | NOT RUN |

### AB12

| Case | Package | Stimulus | Evidence needed | Inspect | Test leads | Primary IDs | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AB12a | H.11 | Restricted API login and ordinary requests. | effective grants, independent admin identity and negative controls | src/ctm/api/auth.py, src/ctm/db.py | - | P35, P63, V03, V04, V80 | NOT RUN |
| AB12b | H.11 | Attempt init, direct writes and role escalation from serving duties. | effective grants, independent admin identity and negative controls | src/ctm/api/auth.py, src/ctm/db.py | - | P33, P91, V05, V06, V07, V08, V09, V81 | NOT RUN |
| AB12c | H.11 | Verify separately authorized admin operations. | effective grants, independent admin identity and negative controls | src/ctm/api/auth.py, src/ctm/db.py | - | V10, V11, V12, V13, V14, V15, V16, V17, V18, V19, V71, V72, V73, V74, V75 | NOT RUN |
| AB12d | H.11 | Check direct, inherited, PUBLIC and settable rights across all lifecycle callers and owners. | effective grants, independent admin identity and negative controls | src/ctm/api/auth.py, src/ctm/db.py | - | P34, P66, P68, P69, P87, P88, P89, V20, V21, V22, V23, V24, V25, V26, V27, V28, V29, V30, V31, V50, V54, V55, V56, V57, V58, V59, V60, V61, V62 | NOT RUN |
