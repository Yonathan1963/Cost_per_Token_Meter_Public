# K04 resource decision for Compose identity evidence

Approved for implementation under variant C. Acceptance and activation remain open.
This supplements [ADR-003-D](../../decisions/ADR-003-D-provenance-based-configuration-binding.md)
and [the resource matrix](COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md). The ADR remains proposed.

## Capacity and trade-offs

Support 4,096 replicas with pool and raw evidence where both are required,
plus room for one additional session per replica on average. This is a
capacity target, not a required session distribution or an identity rule.
At 8,192 sessions the two-path example leaves no additional slots. At
16,384 the example leaves only 5,723 visits. Select 12,288 sessions.
All limits apply together. No valid decision is guaranteed at a boundary.

Windows Python 3.12.10, 4,096 replicas, long fields, synthetic JSONL v1.
Construction peaks are traced bytes at the candidate, across both runs.

| Sessions | Wire bytes | Construction peak | Visits | Visits remaining |
|---:|---:|---:|---:|---:|
| 8192 | 9764963 | 15727375 | 86085 | 13915 |
| 12288 | 11722852 | 18991881 | 90181 | 9819 |
| 16384 | 13676644 | 22252287 | 94277 | 5723 |

The fixture used 69 + 19 times replicas + sessions visits including setup.
Other graphs and failures may exhaust the shared budget sooner. Tracemalloc
excluded the prepared stream and plans. These values do not bound process memory.
The 7B.3 helper decoded generated records only. Its above-limit passes predate enforcement.
Stable trace SHA256 7979fe7a513d2ca6e9fcd4079a6aeaf5d226176a0ec5e68d22082b3bac342066
excludes diagnostic timings and allocation counts.
7B.2-R1 normalized SHA256 a90211712461657e709ab1c6ebc961d5ea976e374d1e972507e1eeb9fc880d77

## External intake contract

Use incremental JSONL v1 with scope once per bundle. Bind each child to
its enclosing bundle. Reject ambiguous, incomplete or misplaced records.
Validate scope and provenance against independent expectations.
Count raw UTF-8 bytes including each terminating LF, before decoding.
Set MAX_EVIDENCE_BYTES (B) to 16,777,216 per invocation. This is the
smallest tested byte candidate covering all 54 v1 fixtures. The 8 MiB
candidate excludes the wide long-field workload even at 8,192 sessions.
Set MAX_RECORD_BYTES to 2,048 including LF. The observed maximum was 780.
Verify legal field widths, escaping and multibyte encodings before acceptance.

Bound reads by remaining capacity plus one detection byte. Stop at the
first excess byte without requesting another chunk. Never buffer the whole
stream. Check known sizes before decoding. Bound each record before parsing.
Reserve each bundle before constructing it (maximum 4,096). Reserve each
session against both MAX_SESSIONS (256 per bundle) and MAX_TOTAL_SESSIONS
(S = 12,288 per invocation) before constructing the session object.
Count duplicates and discarded inputs before filtering. Reset only the local
session counter between bundles. Never reset totals at chunk boundaries.
Existing tuple checks remain defensive. They cannot bound caller allocations.
Keep 4,096 replicas, 4,096 shared findings and 100,000 shared visits.

On overflow stop with a fixed redacted error, no partial decision and no
input values in diagnostics. Use fresh counters for independent invocations.

## Required verification

K04-01 through K04-04 isolate B including multibyte and streaming boundaries.
K04-05 and K04-06 isolate bundle and local session construction stops.
K04-07 through K04-09 isolate S across bundles and chunks with byte headroom.
K04-10 checks recovery. Additionally test 2,047, 2,048 and 2,049 byte
records including LF, split UTF-8, scope transitions and early termination.
Keep diagnostic reduced limits separate from acceptance. Record unreachable
combinations. K04, K05 and D01-D18 remain unexecuted at this decision.
