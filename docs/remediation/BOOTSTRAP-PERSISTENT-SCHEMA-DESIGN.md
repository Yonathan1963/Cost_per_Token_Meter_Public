# Persistent bootstrap schema proposal

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Source commit a5c366e661d4c0eafd463cce1f28e707b75843bc. The proposed schema has no migration yet. Existing migration files and principal data stay unchanged. This design supplements [ADR-003-F](decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md), the [lifecycle design](BOOTSTRAP-LIFECYCLE-DESIGN.md) and the [decision contract](BOOTSTRAP-DECISION-CONTRACT.md). See the [persistent test matrix](regression/F-01/BOOTSTRAP-PERSISTENT-ACCEPTANCE-MATRIX.md).

## Evidence and limits

10N replay SHA256 3fd1e7a428d10ea965b576b5f89df9cabac9302db839085533cb3ad4231102a1

10O source observation SHA256 78091ba680e6cdbb84aeb9660ee799f6306f5524ad26d837b928a029fcb740a8

- **10O.1B** migrate.py version in done at 57, mismatch at 58. Body [(59, 'Expr')]. Calls [(59, 'log.warning')]. Enclosing statements [(58, 'If'), (60, 'Continue')].
- **10O.1C** On normal return from warning, continue skips the existing version. The branch does not explicitly reject checksum drift. Hold bootstrap until a strict ledger check succeeds.
- **10O.1D** 0002 ctm_audit_append body starts at line 232. Body SHA256 97ac2c750cae691ea7554553c85db92be4634835b6d42c25e6b59d16b2af25e2.
- **10O.1E** OLD explicit top-level token_sha256 subtraction pattern present. No general redaction guarantee.
- **10O.1E** NEW explicit top-level token_sha256 subtraction pattern present. No general redaction guarantee.
- **10O.1F** DO blocks (migration, line, audit trigger mention, table literal candidates) [('0002', 264, True, ['adapter_instance', 'api_key', 'app', 'characteristic_def', 'cost_pool', 'deployment', 'gpu', 'gpu_assignment', 'invoice', 'meter', 'node', 'parameter', 'power_price', 'principal', 'rack', 'rate_card', 'route_policy', 'site', 'tenant', 'tenant_contract', 'token_weight'])]. Direct trigger candidates [('0002', 261), ('0004', 136), ('0004', 138)]. Dynamic targets require catalog confirmation.
- **10O.1G** Append markers in source order [(237, 'pg_advisory'), (240, 'order by'), (240, 'limit'), (241, 'insert into'), (241, 'prev_hash')]. Inspect lock scope, ordering and empty chain behavior. Concurrent behavior unverified.

These are static observations. Verify dynamic dispatch, effective grants, ledger behavior and concurrency in a separate lab. An existing version must match the complete approved migration prefix including names and checksums. Reject gaps, substitutions, unknown versions and checksum drift before new DDL or lifecycle work. Compare using the reviewed runner encoding and newline rules. Record raw file pins separately. Never rewrite ledger history to make a mismatch disappear.

## Storage decisions

Use one approved principal store per installation. All keys and mandatory bindings are non-null. Use stable canonical identifiers issued independently of the caller. Reject aliases, unknown mappings and ambiguous multi-schema installations. Bind the volume and current writer generation separately so a restored copy cannot authorize itself. Use restrictive foreign keys without cascading deletion. A lifecycle record survives account removal.

| Relation | Proposed keys | Required evidence and checks |
|---|---|---|
| bootstrap_scope | Primary key (cluster_id, database_id, schema_id), unique installation_id UUID | Positive state_version and bigint revision, origin FRESH or ADOPTED, state PENDING or INITIALIZED. Preserve original authority and initialization references. |
| bootstrap_operation | Primary key (scope_id, operation_id), scope_id references installation_id | Immutable purpose, executor, target, request binding, expected revision, resulting revision and bounded outcome. A changed request cannot reuse an ID. |
| bootstrap_approval_consumption | Primary key (issuer_namespace, approval_id) | Composite operation reference, approved purpose, revision and expiry. Enforce single use across scopes within the authority namespace. |
| bootstrap_event | Primary key (scope_id, operation_id, kind, sequence) | Composite operation reference. For transition success require a resulting revision and separate uniqueness on (scope_id, resulting_revision) and (scope_id, operation_id). |
| bootstrap_delivery_receipt | Primary key (issuer_namespace, delivery_id), unique (scope_id, operation_id, credential_revision) | Composite operation reference. Verify target, expiry, unconsumed delivery gate and exact credential revision under lock. |

The operation reference on each child uses both scope_id and operation_id. Sequence must be positive. Multiple attempts may be recorded. A successful transition requires exactly one local success event. Conditional uniqueness limits duplicates. An authorized transition routine must also verify event existence and binding before commit. Test direct-write denial and interrupted execution. Separate receipt confirmations from lifecycle transitions.

## State, transactions and recovery

1. UNKNOWN describes missing or inconclusive evidence. No account count, missing marker or successful migration grants provisioning. Require independently verified fresh storage, current issuer and executor, unused approval, trusted time, revocation check, reviewed ledger and exclusive writer control. Repeat after reconnect and immediately before reservation. P9 authorizes review only.
2. R03 permits the first marker under a provisioning grant. Serialize absent-row races with both scope keys. Commit PENDING revision 1, operation, approval consumption and success event together. A conflicting writer aborts. Never overwrite the winner. A confirmed rollback leaves none of these records.
3. For initialization lock the scope, principal IDs in stable order, then audit append. Fence competing administrative writers. Verify a separate grant and exact expected revision under lock. Insert exactly one approved operator. Reject principal ID or token digest collision and zero affected rows. Advance the revision once and commit INITIALIZED with the associated operation, consumption and success event. Confirmed rollback retains PENDING.
4. Adoption requires independent legacy evidence and separate authority. Create INITIALIZED with ADOPTED origin, initial revision 1 and durable adoption evidence in one transaction. Preserve active and disabled accounts, credentials and producer references. No automatic fallback to fresh storage.
5. Keep INITIALIZED through disablement, lockout and recovery. Require target-specific repair authority. Rotation alone cannot reactivate. Release a delivery gate only on authenticated confirmation in the same transaction as the receipt and event. Preserve original provenance.
6. On uncertain commit, suspend retries. Reconcile receipts, revisions and events with independent deployment history. Authorize status reads before disclosing existence. Exact authorized requests receive bounded outcomes only. A confirmed abort permits bounded retry after revalidation. Expired execution authority never permits a new write.
7. Reject stale generations, copied approvals and unfenced writers. Withhold readiness during unresolved promotion or restore. External history and local transactions require a reconciliation protocol. Local constraints cannot guarantee single use across clones.

## Access and audit

R02 restricts owner-equivalent DDL to an isolated approved migration window. Verify session termination and withdrawal on every exit. Keep provisioning, adoption, initialization, repair, receipt verification and status lookup separate. Review direct, PUBLIC, inherited, settable and owner powers. API reads a narrow readiness projection only. Seed, worker, collector and simulator receive no lifecycle execution rights. Block old writers during cutover.

Keep bootstrap_event separate. Allow only opaque scope, operation and authority references, event kind, sequence, revisions, reason code and time. Exclude row snapshots, tokens, digests, passwords, connection strings and raw approvals. Require append-only privileges. Do not attach the generic row trigger. Consider opaque audit_log correlation only after review. Local audit failure aborts the transition. Lost external acknowledgement permits idempotent redelivery without a new transition.

## Open decisions and release hold

Ratify canonical namespace, operator role, evidence lifetime, receipt authority, physical key types, audit serialization, exact ACLs, independent durability and reconciliation. Test migration integrity, old-writer exclusion, alert ownership and rollout compatibility. No rollout until separately approved. The parent matrix retains all 62 subcases as NOT RUN.

## 10P-R1 | Review requirements

**PROPOSED | F-01 OPEN | NO ACTIVATION**

Review SHA256 e68f656fd36324a192f2a4bc4c22ac5ea13237efb6f03077e31337b6b482eaa1

These requirements refine the preceding proposal. Apply the stricter expectation when reading P01-P40. They describe future behavior. No case has run.

### N01 | Ledger before DDL

The baseline warns and continues on checksum drift. Require a separate strict preflight under the migration lock before any DDL, including ledger creation. Compare the approved ordered prefix with all ledger versions, names and checksums. Reject duplicates, gaps, future rows, renames and altered content. Fail closed on read errors. Verify the suffix against the release manifest. Check again on reconnect. No history repair, later DDL, marker or approval consumption on failure.

A missing ledger is exceptional. Require independent new-storage attestation, exclusive control, an empty reviewed inventory, no conflicting history and a current migration grant. An empty table or absent principal is insufficient. A created but empty ledger after interruption requires reconciliation. Apply each approved migration with its ledger entry in one transaction. Recheck the complete ledger before any lifecycle mutation. Migration grants never authorize provisioning.

### N02 and N03 | Canonical store and races

Use immutable authority-issued cluster, database and managed-schema references. Resolve aliases against a versioned independent registry before comparing keys. Never derive identity from hostnames or database names alone. Preserve the installation UUID across approved writer changes. Never reassign it to another store. Verify volume lineage and the current fenced writer generation separately. Reject unrecognized aliases, ambiguous mappings and unsupported multi-schema stores.

For P07 and P08 require exactly one committed winner when both contenders are independently admissible and one may win. Count one scope, one operation, one consumption, one approval receipt and one success. The loser must leave no residue. If the external authority already reports contradictory bindings, neither contender may write. P08 must distinguish these fixtures explicitly. N03 remains OPEN pending approval of the authority, alias registry and generation protocol.

### N04 | Single use across stores

Canonicalize issuer aliases before checking the approval key. Independent issuers may reuse the same local number only with independent valid grants. Bind the issuer, purpose, operation, expected revision, request, store, volume and generation. Require an exclusive external claim bound to the operation before local consumption. A network partition, stale grant or unknown claim blocks new writes. Local uniqueness only covers one store. Record a durable local receipt referencing the claim. Reconcile unmatched claims and lost replies against independent history. Never release a claim merely on timeout. Cross-store claim protocol and durability remain open.

### N05 | Success evidence

A transition must affect exactly one scope row at the expected revision and produce exactly one matching operation and success event in the same commit. Reject missing or null resulting revision, wrong scope, mismatched operation, duplicate success, stale revision, overflow and zero rows. Enforce both success keys and a mandatory commit-time existence check. Exclude direct writers. Verify exact event semantics, not just FK existence. Confirm a subsequent valid transition can succeed. A denied attempt never advances revision.

### N06 and N07 | Audit ordering and confidentiality

Acquire scope first, then all affected principal and dependent locks in stable order before any principal DML. The automatic trigger can take the transaction audit lock during DML. Require every participating writer to follow the same order. No acquisition of earlier locks after audit entry. Append local transition evidence before commit. Bound waits and roll back on append failure. Exclude unmanaged writers. Audit reuse stays blocked until tests show a single predecessor chain under supported isolation levels, including first append, reversed arrivals and rollback. Timestamps alone cannot establish commit order.

Inspect direct and dynamically attached triggers in the target catalog. Top-level token_sha256 removal is insufficient for nested fields. Use synthetic sentinels in OLD, NEW and nested values. Inspect persisted audit, events, failures, logs and responses using redacted assertions. Block reuse on any leak. Allow only the fields listed above.

### N08 and N09 | Authority boundaries

R01 requires an independently authenticated receipt verifier. Bind target, operation, gate, delivery and credential revision. Reject expired, replayed, wrong-target or wrong-verifier evidence. Commit release and one receipt event together. Audit failure preserves the closed gate. Confirmation never changes roles or disabled status. Require separate authority for reactivation.

R02 requires an isolated owner-equivalent migration session. Capture scope, effective identity, allowed DDL and window limits. Exclude pooled sessions, bootstrap inputs, adoption and lifecycle calls. On success, failure and timeout terminate sessions and prove authority withdrawal. Block rollout if evidence is missing. Test inherited, settable and PUBLIC paths separately.

### N10 and N11 | Retry and writer continuity

After confirmed noncommit revalidate identity, ledger, authority, grant, time, revocation and revision. Retry only the unchanged operation within budget with explicit permission. Exhaustion, changed input or expired execution authority denies mutation. Unknown outcome suspends retry. Require independent scoped read authority before disclosure. Return only a bounded outcome and the historical and current revisions for an exact authorized match. Unauthorized known and unknown operations share the same external denial.

After promotion require affirmative old-writer fencing, authoritative generation, matched storage identity, reviewed durability and agreement of operation, revision, receipt, success and external history. Missing or contradictory evidence keeps both writers blocked. Resume only after positive reconciliation and fresh authorization. Restore, clone, lockout and recovery never reset INITIALIZED or reopen provisioning.

### N12 | Traceability

RULE-P1 through RULE-P9 and RULE-S1 through RULE-S6 denote decision rules. K identifiers denote offline families. P identifiers with two digits denote persistent cases. AB identifiers denote parent subcases. The matrix assigns one primary package per parent. H.15 independently evaluates all 62 after integration. N12 remains OPEN for owner ratification and execution evidence. No rule IDs in code or existing contracts change.

## 10Q-R1 | Persistent state review decisions

**PROPOSED | F-01 OPEN | NO ACTIVATION**

These refinements govern the corresponding earlier examples. Every case remains NOT RUN. The review identifies required evidence for future integration.

### Q01 | Status disclosure (N10, P73-P74)

Authorize the reader independently before lookup. For an exact authorized match return only the bounded outcome, historical result revision and current scope revision. Never expose principal fields, credential material or internal failures. A changed binding discloses no operation existence. Every lookup is read-only.

### Q02 | Package continuity (N12)

Restore the 7H primary assignments. H.10 owns AB01e because the first marker establishes storage identity. H.13 owns AB06e because a competing disablement constrains recovery. H.12 supplies secondary transaction and race checks for both. Owner ratification remains open.

### Q03 | Arbitration across stores (N02-N04, P48-P49, P81)

For the positive race use a single reachable authority with a healthy exclusive claim service and no existing assignment. Both stores must be candidates for the same unassigned installation under one decision. Only the winning binding may commit. Observe the external claim and both local stores. Contradictory proofs block both contenders. Before a claim, a partition blocks new work. After an uncertain claim, hold further writes until reconciliation. Never infer a winner from a timeout. Selection of the authority and its durability protocol remains open.

### Q04 | Custody and audit delivery (N08, P82-P83)

P30 and P67 require independently confirmed custody. Unknown custody closes the gate even on a late acknowledgement. Reject the old credential and keep the undelivered revision unusable. Require a separately approved replacement with a new revision and gate. Never replay a secret or infer reactivation. For P32 persist one event ID with the repair. Retry only delivery of that event within the approved attempt limit and deadline. Stop at the first limit, alert on missed deadline and reconcile using the same ID. Missing limits block delivery retries. No repair is repeated.

### Q05 | Ledger fault boundary (N01, P84-P86)

Capture the ledger, lifecycle and principal baseline independently. Under the migration lock, distinguish duplicate version, unreadable history and a previously created empty ledger after interruption. Stop before any DDL in all three trials. Require reconciliation for interrupted creation. Preserve all prior evidence and record the refusal outside the lifecycle store.

### Q06 | Migration exits and adoption (N09, P87-P90)

Reject bootstrap inputs before granting the migration session. Deny lifecycle calls throughout the window. For every exit correlate the effective identity, scope, approved interval and actual session termination with independent withdrawal evidence. For pre-session refusals prove no grant was issued. Missing evidence blocks rollout. Owner-equivalent access requires independent enforcement and observation outside the migrator. Demonstrate adoption later under a distinct scoped grant after verified withdrawal.

### Q07 | Commit and audit controls (N05-N07, P91-P94)

Compare actual grants and trigger attachments, including dynamically installed targets, with the reviewed catalog before testing. For every supported isolation level record lock acquisition, trigger firing, append order and commit visibility from an independent reader. Reverse arrivals on empty and populated histories. Require one matching success for each committed transition and none for aborts. Block audit reuse if ordering, redaction or predecessor continuity cannot be proven. Verify recovery against concurrent disablement separately.

### Q08 | Write authority after promotion (N11, P95-P96)

Record service eligibility separately from mutation eligibility. Recheck old-writer fencing, authoritative generation, storage lineage, durability and matching independent operation, revision, receipt and event history immediately before a write. Require fresh scoped authorization for a new operation. Preserve the earlier outcome. Any uncertain fact suspends writes. Policy, evidence sources and rollout approval remain open.
