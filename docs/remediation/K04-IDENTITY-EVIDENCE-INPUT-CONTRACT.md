# K04 identity evidence input contract v1

Proposed implementation specification for F-01. No runtime activation.
[Resource decision](regression/F-01/K04-RESOURCE-DECISION.md) governs limits.
[ADR-003-D](decisions/ADR-003-D-provenance-based-configuration-binding.md)
remains proposed. [Acceptance matrix](regression/F-01/COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md)
remains unchanged.

## 1. Boundary and framing

Accept raw binary input or a bounded binary reader. Never open a path,
resolve credentials, interpolate, decompress or contact a service here.
Use fresh counters per invocation. Charge actual bytes including whitespace,
escapes and LF. Reject known inputs over 16,777,216 bytes before decoding.
For streams, request at most the lesser of remaining input and record room
plus one detection byte. Require a compliant reader, handle short reads,
treat only empty bytes as EOF and reject invalid returns. Process in order,
including multiple lines per read. Stop on first excess byte without a further
read. Check total before record on a simultaneous overflow. Never accumulate
the entire stream in the reader.

Each record ends with LF and occupies at most 2,048 bytes including LF.
Reject BOM, raw CR, blank lines, missing final LF and invalid UTF-8.
Frame bytes before strict decoding. Support split multibyte sequences.
Check JSON nesting before recursive decoding with string and escape awareness.
Only objects, strings and integers are needed. Maximum object depth is three
(root, scope, target). Reject arrays, duplicate decoded keys at every level,
unpaired surrogates, floats, constants, booleans, null and trailing values.
Allow JSON space and tab padding within the byte cap. Key order is immaterial.

## 2. Closed record schema

Every record requires a string field named type plus exactly the listed
additional fields. No implicit defaults or extension fields.

| type | Additional fields | Order |
|---|---|---|
| header | version | First, exactly once, integer 1 |
| bundle_begin | scope | Opens a bundle |
| resolved | origin, identity_ref, login | Exactly once immediately after opening |
| catalog | origin, cluster_id, login, login_oid, capability, capability_oid | At most once before sessions |
| session | origin, cluster_id, path, session_id, session_user, session_oid, current_user, current_oid | Zero or more after resolution |
| bundle_end | None | Closes the current bundle |
| footer | bundles, sessions | Exactly once followed by EOF |

Allow zero or more complete bundles. Footer totals are nonnegative integers
equal to observed counts. Never use declarations for allocation or admission.
Reject nested, orphaned, incomplete or reordered records. The measurement
header field fixture is excluded. No free text is added for testing.

Scope contains exactly target, kind, consumer, duty, replica, revision,
inventory_digest and capture. Target contains exactly environment, cluster,
database and schema. Inherit scope only inside the current bundle. Supply
origin per child. Clear inherited state on close. Preserve order and
multiplicity. Never infer one child's origin or role from another.

## 3. Field rules

Apply DutyTarget, _Record, ResolvedIdentity, CatalogIdentity, SessionIdentity
and IdentityEvidence invariants. Names for roles and target components match
`[a-z][a-z0-9_]{0,62}` with existing schema restrictions. Other labels match
`[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}`. Use full matches. Kind is service or cli,
path is pool or raw, inventory_digest is 64 lowercase hexadecimal characters.
OIDs are integers from 1 through 4294967295. Reject session ID duplication
within a bundle. Preserve missing catalog and empty sessions for coverage checks.

Revision is a positive JSON integer subject to the record byte limit.
Do not infer a 32-bit bound from the sample. Reject conversion failures
without truncation. Compare against the independently pinned revision during
validation. The 1,278-digit result applies only to the 7C.1 compact layout.
A decoded value may fit while its escaped representation exceeds the cap.

## 4. Construction and evaluation

After framing and validating the record shape, reserve the bundle at
bundle_begin before constructing its model. Maximum 4,096 bundles. Reserve
each session atomically against both 256 per bundle and 12,288 per input
before constructing SessionIdentity. Only the local session count resets
between bundles. Charge duplicates and discarded entries before filtering.
Never reset at chunk boundaries. Return evidence only after footer and EOF.
On failure discard partial state and stop with a fixed redacted diagnostic.
Do not expose raw values, parser exceptions or partial decisions.

Keep K03 tuple checks and the shared 100,000 visits and 4,096 findings.
Pass the original visit budget through evaluation. Bind target, capture,
inventory digest, revision, duty, replica, required paths and identities
to independently reviewed expectations. Parsing cannot prove authenticity,
privileges or live session state. No decision follows an intake failure.

## 5. Acceptance obligations

K04-01 through K04-04 isolate raw byte admission. Use legal JSON padding
to reach exact lengths. K04-02 exercises valid multibyte UTF-8 at the
framing layer. Separately prove schema rejection of non-ASCII labels.
If end-to-end multibyte success is required, keep that criterion open
pending explicit reconciliation. Never count a framing pass as full acceptance.
K04-05 through K04-09 instrument constructors and reader calls at each
boundary, including split records. K04-10 checks independent recovery.
Also cover 2,047, 2,048 and 2,049 bytes, escaped equivalents, duplicate keys,
invalid order, footer drift, redaction and no downstream call on failure.
These are test obligations only. K04, K05 and D01-D18 remain open.
