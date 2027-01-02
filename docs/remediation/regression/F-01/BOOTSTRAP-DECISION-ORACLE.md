# Bootstrap decision oracle

4C.15H.9U.2 | PROPOSED | F-01 OPEN | All variants NOT RUN

The [catalogue](BOOTSTRAP-DECISION-ORACLE.json) expands the [test plan](BOOTSTRAP-DECISION-TEST-PLAN.md)
against the [contract](../../BOOTSTRAP-DECISION-CONTRACT.md). The [matrix](BOOTSTRAP-ACCEPTANCE-MATRIX.md)
remains unchanged. The catalogue pins six LF sources, the 9O commit and the
9U.1 review. Expected decisions were assigned manually from the contract.
Only names of internal codes are transcribed from its two ordered tables.
The 14 candidate files are integrity inputs to the preflight only.

## Scope and evidence

49 families, 251 variants, 18 distinct matrix citations. The 62 acceptance
subcases remain NOT RUN. Counts are design inventory. A later runner must
store observations separately and compare against this frozen catalogue.
Never derive expected results from the candidate or count citations as tests.

* MODEL (23 families, 78 variants) targets synthetic decisions only.
* SPLIT (24 families, 170 variants) separates a model decision from raw input,
  adapter, persistence or integration evidence. The layer is inherited from
  the family. Individual controls may require fewer layers.
* POLICY (2 families, 3 variants) records proposed lockout and alert behavior
  for K15 and K29. Leave approval open even when a simulation agrees.

Record each independent assertion and missing observation. FAIL records any
contradiction. PARTIAL requires some verified obligations and outstanding ones.
BLOCKED requires a named missing prerequisite. PASS requires every applicable
obligation. Keep unexecuted variants NOT RUN and retain policy holds. Never
infer live safety from supplied flags. No deployment or migration is authorized.

## Fixture conventions

Start each variant with a fresh copy. Apply changes as named overrides, never
carry state across rows. An empty change set is the positive control. Use
synthetic integer ticks, a closed clock uncertainty window and [start,end).
Versions and deadlines are examples only. F includes matching independent
request, grant and inventory copies. Change only the specified source.
A mismatch changes one submitted binding against fixed trusted copies.
Request ID identifies the attempt, operation ID survives retries. Unrelated
grants do not affect serving. L uses an independent reader, R a confirmed
abort, D a resolved API binding graph, P a coherent pending marker, I a
verified initialization and A an approved adoption. FL pairs F and L for
the same operation. H combines F with the existing I target after promotion.
H has all seven K49 confirmations unless overridden. Missing confirmation,
failed fencing or a clone makes continuity disputed for both decisions.
H uses the probe's marker and revision, overriding F. A PENDING override
clears initialized verification. No positive promotion authorizes mutation.

MISSING removes one field, UNKNOWN represents an indeterminate fact.
For invalid envelope fields UNKNOWN denotes a wrong type outside the allowed
domain, never a valid identifier string. For K38, approval is the envelope
ID, grant the independent approval, issuer the grant origin, binding the
verified match, complete the residual prerequisite. Marker uncertainty
without contradictory history is residual P4 for fresh mutation. Specific
revocation and consumption denials precede this fallback. Preserve duplicate
keys as raw pairs. Do not repair malformed input in fixture construction.
Use separate raw and typed assertions. A failed parse alone cannot establish
the expected mapped decision. A failed query cannot imply an absent marker.
ABSENT and UNKNOWN tags remove the marker payload. Outer versions remain.
Unmodified compatibility accepts only the base fixture versions.

## Assertions

Expected tokens are conjunctive unless they describe distinct operations or
replicas. Use the ordered P and S rules independently. P9 and RECHECK permit
only further checks under lock. STOP and DISCARD bar automatic action.
BLOCK_BOTH requires evidence from both writers. CLEAR clears only the binding
gate. BLOCK includes empty, inherited, masked or unresolved bindings.
DENY_INIT and PRESERVE require unchanged pending state and revision with
no creation, consumption or success event. Every row inherits NO_EFFECTS.
Use traps and immutable snapshots. Alerts and HTTP events are captured by
in-memory spies. Never send them. NO_PROVISION, NO_PROOF_LOOKUP and NO_LOOKUP
also forbid the indicated calls. ALERT and ESCALATE belong to a separate monitor.

BOUNDED permits only the original outcome and historical and current revisions.
DENIED requires one externally indistinguishable refusal before any disclosure.
For K39 apply changed inputs to both mutation and lookup. For K40 compare
responses across absent and present records. Execution expiry leaves read
authority independent. K26 and K36 require a fresh decision after the indicated
transition. Discard the first result. For K13 BOTH applies to both replicas.
For K32 the failed replica gets S1, its peer S5. Both remain live.

Liveness equals positive process health alone. Final readiness requires S5,
positive process health and a responsive probe. LIVE and NOT_LIVE are separate
assertions. HTTP tokens reference the proposed response allowlist in JSON.
For each responsive failure require a fresh server ID and exactly the matching
ID and bounded reason in the event. For failed process health with S5 use
PROCESS_UNHEALTHY, otherwise retain the lifecycle failure. REDACT forbids
sentinels, exception text, caller IDs, credentials and account fields in output
and events. Repeat means independent invocations. Compare IDs across failures.
HTTP compatibility remains open. Missing adapters cannot pass these checks.

## Family index

| Family | Subcase | Layer | Variants | Review focus |
|---|---|---|---:|---|
| K01 | AB01c | MODEL | 2 | interval and advisory result |
| K02 | AB01c | MODEL | 2 | approval and limits independently |
| K03 | AB05b | MODEL | 2 | duty vs executor |
| K04 | AB05b | MODEL | 10 | vary every binding |
| K05 | AB05d | MODEL | 8 | trusted window endpoints |
| K06 | AB05d | MODEL | 4 | stale folded into non-revocation |
| K07 | AB05e | SPLIT | 3 | clone and transferred evidence require source adapter |
| K08 | AB05e | MODEL | 3 | fresh vs prior initialization |
| K09 | AB04a | SPLIT | 4 | adoption provenance not independently represented |
| K10 | AB04b | MODEL | 5 | explicit tagged states |
| K11 | AB04b | MODEL | 3 | compatibility before reconciliation |
| K12 | AB04b | SPLIT | 1 | no HTTP body or sentinel adapter |
| K13 | AB06a | SPLIT | 4 | synthetic probes only, no API startup |
| K14 | AB05a | SPLIT | 4 | empty and present collapse to same fact |
| K15 | AB04c | POLICY | 1 | lockout policy and alert authority pending |
| K16 | AB07e | MODEL | 2 | expiry before consumption |
| K17 | AB01d | MODEL | 2 | uncertain outcome vs history |
| K18 | AB04b | SPLIT | 2 | raw conversion and error sanitization pending |
| K19 | AB05b | SPLIT | 3 | duplicate envelope cannot survive typed construction |
| K20 | AB05d | MODEL | 2 | unknown consumption vs time |
| K21 | AB05b | SPLIT | 3 | malformed envelope and clone need adapter |
| K22 | AB05b | MODEL | 2 | writer and exclusivity are separate |
| K23 | AB05d | MODEL | 3 | add multi-fault fixture |
| K24 | AB07f | MODEL | 3 | separate marker from consumption |
| K25 | AB07e | MODEL | 4 | compare historical and current revisions |
| K26 | AB01d | SPLIT | 3 | reconnect and lock boundary not observable |
| K27 | AB04b | MODEL | 3 | unavailable represented as Gap |
| K28 | AB04b | SPLIT | 5 | invalid raw tag conversion missing |
| K29 | AB04c | POLICY | 2 | monitor escalation outside API, approval pending |
| K30 | AB04b | SPLIT | 12 | no response builder, correlation ID or events |
| K31 | AB05a | SPLIT | 4 | inherited and masked absence supplied by resolver |
| K32 | AB06a | MODEL | 2 | swap failed synthetic replica |
| K33 | AB08e | SPLIT | 2 | receipt and lag summarized upstream |
| K34 | AB08f | SPLIT | 2 | no physical writer fencing |
| K35 | AB08g | SPLIT | 1 | restore evidence external |
| K36 | AB08d | SPLIT | 2 | no reconnect hook in classifier |
| K37 | AB05b | SPLIT | 2 | missing request ID fails before assessment |
| K38 | AB05b | SPLIT | 89 | required typed fields cannot all be omitted |
| K39 | AB07f | MODEL | 2 | separate lookup and mutation |
| K40 | AB07e | MODEL | 5 | uniform refusal |
| K41 | AB07g | MODEL | 4 | confirmed abort and budget |
| K42 | AB07c | MODEL | 2 | contradictory history supplied independently |
| K43 | AB04b | SPLIT | 4 | missing tag and lifecycle field need adapter |
| K44 | AB04b | MODEL | 3 | unsupported version wins over stale |
| K45 | AB04b | SPLIT | 5 | proposed HTTP bodies and event pairing absent |
| K46 | AB01c | SPLIT | 2 | no durable event or consumption observation |
| K47 | AB01c | SPLIT | 3 | expiry and revision testable, persistence external |
| K48 | AB08f | SPLIT | 2 | two-writer exclusion external |
| K49 | AB08d | SPLIT | 8 | independent HA confirmations aggregated |
