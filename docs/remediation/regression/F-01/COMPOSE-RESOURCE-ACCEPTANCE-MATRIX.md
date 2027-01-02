# F-01 Compose resource acceptance matrix

**40 of 40 synthetic resource criteria passed.** These cases cover K01-K05 of
[ADR-003-D](../../decisions/ADR-003-D-provenance-based-configuration-binding.md).
They do not authorize deployment or close D01-D18, C04 or F-01.

## Consolidated evidence at 4C.9

Base commit `1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2` plus local
candidates. Results summarize successive Windows runs. No single run
exercised all 40 cases on the final tree. The first three trace hashes
below are transcribed from run logs. The consolidation verifies the K04
and K05 reports and the external K05 archive against pinned bytes.

| Scope | Cases | Evidence |
| --- | ---: | --- |
| Scanner | 7 | 4C.4C trace `9be44e85368d3d5321c29b5793825710e1836f6f43ecd2eeecfa48672dba1145` |
| Findings | 10 | 4C.5E evidence `ee6b1ab89ec7a466906ec5213fe34be1280ac1c1f529f4fc9359b9092d3a69ab` |
| Bundles | 8 | 4C.6C evidence `eefd2b5adea186d70e79d1554d45b9222bd8bdbfb1d521c3f80379d386b4d27c` |
| Intake | 10 | [4C.7D.6 report](K04-CONSOLIDATED-ACCEPTANCE-REPORT.md) |
| Measurements | 5 | [4C.8B report](K05-MEASUREMENT-ACCEPTANCE-REPORT.md) |

4C.6B.5 adapted K02-03i, K02-03o and K02-07a/b to keep the K03 gate
nonbinding while exercising the finding limit. Cross-regression SHA256
`e286e71833edfaabd42eab3528328b963e971cad57c2474b3dc78d236bab0f5b`.

[K04-02 clarification](K04-02-UTF8-DECISION-AND-EVIDENCE.md) counts nine
mandatory observations as one criterion. Exact-length multibyte framing
succeeds. Field validation still rejects disallowed identity characters.
See the [resource decision](K04-RESOURCE-DECISION.md) and
[input contract](../../K04-IDENTITY-EVIDENCE-INPUT-CONTRACT.md).

At 4C.9 the duty cases were pending. The subsequent
[4C.13G.1 replay](COMPOSE-SERVICE-DUTY-ACCEPTANCE-REPORT.md)
passed all 18 offline cases. ADR-003-D remains proposed. No live trust,
database identity or deployment approval follows from these results.
Original matrix SHA256
`9d1e73f99997ba4825e305a3ac5cb52522ccfc498685719e471ba01a42d96517`.

## Execution and evidence

Use isolated synthetic fixtures and a fresh shared visit budget per invocation.
Keep other limits nonbinding unless the case tests precedence. Use independent
expected results. Count calls and allocations at the stated boundary with
test spies. Exclude fixture preparation from producer counters. Restore
instrumentation even on errors. For every hard stop require no partial
decision, no sensitive output and no modification of caller inputs.

Record revision, configuration, case ID, fixture digest, observed counters,
outcome, sanitized evidence reference and repeat result in a separate report.
Only a complete matching observation earns PASS. Record mismatches as FAIL.
Unexecuted or blocked cases remain NOT RUN with a reason. OFFLINE_PASS and
REJECT are validator outcomes. Either can satisfy a case.

K01 uses the current 100,000 visit ceiling. K02 tests a shared
4,096 allowance. K03 tests a separate 4,096 actual-bundle ceiling.
K04 uses B for raw input bytes and S for total sessions per invocation.
For this offline adapter B = 16,777,216 and S = 12,288. Use controlled smaller limits to isolate mechanisms where needed.
Label these runs diagnostic. Exercise session cases with sufficient byte
headroom and byte cases below all count limits. Document unreachable
combinations. Never infer S from a benchmark.

## K01 - Scanner admission

| ID | Setup and action | Required observation | Status |
| --- | --- | --- | --- |
| K01-01 | Start with 100,000 visits used and valid YAML | GRAPH_VISIT_LIMIT before scanner entry, zero scanner calls | PASS |
| K01-02 | Repeat with malformed YAML at exhaustion | Budget error precedes syntax checking, zero scanner calls | PASS |
| K01-03 | Start with one visit left and a valid multi-visit document | One scan starts, visit 100,000 succeeds and attempt 100,001 stops | PASS |
| K01-04 | Exhaust exactly on document one and supply a second | One scan total, second document denied before scanning | PASS |
| K01-05 | Compare direct and batch entry on the pinned Compose fixture | 461 visits for one and 922 for two, no admission surcharge | PASS |
| K01-06 | Supply malformed YAML with ample budget | Scanner entered once and original syntax failure preserved | PASS |
| K01-07 | After denial retry the fixture in an independent invocation | Fresh budget succeeds at 461, exhausted budget stays exhausted | PASS |

## K02 - Combined finding allowance

| ID | Setup and action | Required observation | Status |
| --- | --- | --- | --- |
| K02-01 | Duty producer emits 4,095 valid findings | REJECT with exactly 4,095 ordered findings | PASS |
| K02-02 | Identity producer emits 4,096 valid findings | REJECT with exactly 4,096 ordered findings | PASS |
| K02-03 | Request 4,097 from a single producer, repeat per producer | Limit error before construction of finding 4,097 | PASS |
| K02-04 | Request one duty and 4,095 identity findings | REJECT with both sources represented and count 4,096 | PASS |
| K02-05 | Request 4,095 duty and two identity findings | Stop before second identity construction, no combined copy | PASS |
| K02-06 | Request 4,096 from each producer | Stop at attempt 4,097, no 8,192-item traversal, final sort or decision | PASS |
| K02-07 | Include identical repeats up to the cap then one extra | Retain every repeat at cap, next attempt fails | PASS |
| K02-08 | Permute a mixed fixture covering all seven priorities | Same ordered diagnostics and primary DUTY_INVENTORY_DRIFT | PASS |
| K02-09 | Call final decision directly with 4,097 valid findings | Defensive DecisionError/LIMIT before final sort | PASS |
| K02-10 | Exhaust visits before the next in-limit emission | GRAPH_VISIT_LIMIT, no decision, fresh small valid control succeeds | PASS |

## K03 - Actual evidence intake

| ID | Setup and action | Required observation | Status |
| --- | --- | --- | --- |
| K03-01 | Supply 4,095 valid bundles for matching slots with two paths | Count gate admits and complete evaluation yields OFFLINE_PASS | PASS |
| K03-02 | Supply 4,096 matching bundles with two paths | Count gate admits and complete evaluation yields OFFLINE_PASS | PASS |
| K03-03 | Supply 4,097 distinct bundles | Count error before iteration, indexing or filtering | PASS |
| K03-04 | Repeat one reference 4,097 times | Same early count error, no deduplication | PASS |
| K03-05 | Supply 4,097 separately constructed equal bundles | Same early count error, no equality scan | PASS |
| K03-06 | Supply one expected and 4,096 outside bundles | Count error before outside grouping or sorting | PASS |
| K03-07 | Supply two copies for one expected slot within limit | Intake admits, duplicate evidence prevents approval | PASS |
| K03-08 | Supply one valid bundle for two required slots | Intake admits, missing coverage yields REJECT with UNRESOLVED_SOURCE | PASS |

## K04 - Bounded construction

| ID | Setup and action | Required observation | Status |
| --- | --- | --- | --- |
| K04-01 | Provide a valid B minus one byte payload | Byte gate admits, decoded values match fixture | PASS |
| K04-02 | Provide exactly B valid bytes including multibyte text | Gate admits using encoded length, no truncation | PASS |
| K04-03 | Provide B plus one bytes in one input | Byte limit stops before full decoding or object construction | PASS |
| K04-04 | Stream chunks crossing B with no declared length | Stop on first excess byte, no further chunk requests or full buffering | PASS |
| K04-05 | Stream 4,097 minimal bundles within byte allowance | Reject before constructing bundle 4,097 | PASS |
| K04-06 | Supply 256 then 257 sessions in separate single-bundle trials | Accept 256 at local gate, reject before constructing session 257 | PASS |
| K04-07 | Spread S minus one sessions over compliant bundles | Aggregate gate admits, exact count recorded | PASS |
| K04-08 | Spread exactly S sessions over compliant bundles | Aggregate gate admits without resetting between bundles | PASS |
| K04-09 | Spread S plus one across compliant bundles and input chunks | Stop before constructing session S plus one, no decision | PASS |
| K04-10 | After aggregate failure rerun a small independent fixture | Fresh counters, unchanged fixture digest and matching clean outcome | PASS |

## K05 - Measurement protocol

| ID | Setup and action | Required observation | Status |
| --- | --- | --- | --- |
| K05-01 | Run the same fixture in a fresh process and after warm-up | Separate cold and warm records with initialization boundary specified | PASS |
| K05-02 | Measure construction then evaluation with retained inputs | Separate durations, construction peak, retained bytes and incremental evaluation peak | PASS |
| K05-03 | Capture environment and instrumentation settings | Record OS, CPU, interpreter, dependencies, revision, timer and tracing scope | PASS |
| K05-04 | Repeat identical warm fixture at least twice with fresh budgets | Same outcome, ordered findings and visit counts, raw measurements retained | PASS |
| K05-05 | Vary timing samples while holding functional results fixed | No acceptance change from diagnostic timing or traced bytes alone | PASS |

## Historical references only

RB01-RB18 observed scanner entry before denial. RF01-RF20 observed 8,192
combined findings reaching the final check. RS01-RS28 included 65,536
sessions and recovery after limit failures. These runs precede the proposed
changes. None supplies acceptance credit for this matrix.

ADR-003-D draft SHA256 at acceptance
`b9725d0920a713ea2483a30498c1acaa8da89664f311b82c8a8aba8d7a14beeb`
