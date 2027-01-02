# ADR-003-F - Bootstrap lifecycle and recovery

> Historical design record. What the application does today is in the [decision index](README.md).

**Status** PROPOSED. F-01 remains open. No activation.
Review baseline `c1a92ef79ecd333be781c7d1952f4de092c3e2df`. Step 4C.15H.6.

## Decision requested

Adopt option C for design review. Give a one-shot, separately authorized
initializer the sole power to create the first operator. Record the outcome
durably in the same transaction. An operator count describes current access.
It cannot establish that an installation has never been initialized.

## Evidence and limits

The 5L-O review found a token guard, an active-only lookup and a fixed ID
passed to ensure_principal. The next statement calls log.info. A conflict
on principal_id skips insertion, so reaching that log call cannot prove
creation. The unique token_sha256 constraint is a different conflict path.
With only disabled accounts of other IDs the code can attempt creation.
Neither a successful bypass nor a live database outcome was demonstrated.

The API lifespan catches Exception, calls log.exception and can reach yield.
Successful process startup alone cannot attest to initialization. Both
migrate and seed also call bootstrap. Demo principal creation and the
administrative CLI have independent call sites. Review all before cutover.

| Static observation | SHA256 |
|---|---|
| 4J inventory | `2a1f638ce6a90d71338bf1e466f62f06bf13ea95ea288c71527dc0ef5fd909e9` |
| 5K review and hypothetical model | `cc03cfb1fc26962f320c8f34c10802e0e9a3e2e9353b805bf6bc9d2ed53c1443` |
| 5O supplemental source review | `573a22f3074dd14c8442217322e14f74067e9d29b270a2c319cb304a82f2be8b` |

5O resolves the 5K guard recognition gap through the ensure call. It does
not convert the model into a concurrency, privilege or recovery test.

## Alternatives and consequences

| Option | Benefit | Limitation |
|---|---|---|
| A. Inspect principal rows | No new storage | Deletion or restore can erase the apparent installation history |
| B. Maintain a boolean marker | Simple replay check | Ambiguous legacy state, revision and recovery require additional rules |
| C. Versioned installation record | Explicit adoption, serialized transitions and audit correlation | Requires a migration, provisioning authority, compatibility checks and a recovery runbook |

Option C moves startup administration out of the API, migration and regular
seed. It adds an install dependency. A failed initialization blocks first
readiness. Disabling the last operator must never reopen initialization.
A separately approved recovery path must remain usable during lockout.

## Contract boundaries

- [ADR-003](ADR-003-database-role-separation-and-trusted-execution.md) separates ownership and execution. Review new rights independently.
- [ADR-003-A](ADR-003-A-readiness-execution.md) retains the version probe. Lifecycle status needs its own narrow interface.
- [ADR-003-B](ADR-003-B-database-backed-authentication.md) governs principal freshness. Recovery must not create a cache bypass.
- [ADR-003-C](ADR-003-C-static-runtime-login-mapping.md) binds runtime callers. A runtime mapping cannot authorize an initializer.
- [ADR-003-D](ADR-003-D-provenance-based-configuration-binding.md) requires evidence per duty and connection path. Extend inventories before enabling a new job.
- [ADR-003-E](ADR-003-E-simulator-database-isolation.md) keeps the simulator outside database and bootstrap duties.

## Approval boundary

Review the [lifecycle design](../BOOTSTRAP-LIFECYCLE-DESIGN.md) and
[acceptance matrix](../regression/F-01/BOOTSTRAP-ACCEPTANCE-MATRIX.md)
together. Decide the installation scope, authority, recovery approvals,
readiness interface and rollout order before implementation. This draft
changes no earlier ADR status. Implementation, lab execution and activation
each require an explicit decision.

## 6O - Clarifications after independent review

The proposed first marker requires a separate, time-bound authority for
verified fresh storage. Legacy adoption preserves existing access state.
A read grant for a past outcome cannot authorize a new mutation. After
failover, require a fenced writer and reconciled committed history before
retry. Neither a credential rotation nor its redelivery implies permission
to reactivate an account. Separate deployment prerequisites from serving
readiness in both Compose and Helm.

The matrix retains the original 38 named subcases and adds 24 controls.
All 62 remain NOT RUN. The 6N review identified specification gaps and
did not execute the proposed behavior. Physical grants, rollout deadlines,
durability guarantees and recovery delivery controls require separate
implementation review. ADR-003-F remains PROPOSED.

## 6P-R1 - Scope of the proposed decision

- R01. A designated receipt verifier may release only the delivery gate for
  the confirmed recovery operation and credential revision. It has no power
  to reactivate a principal. A separate login remains an implementation choice.
- R02. ADR-003 treats the dedicated migrator as owner-equivalent during
  authorized schema work. Isolate that authority and exclude bootstrap
  credentials and routine lifecycle calls from migration jobs.
- R03. Only independently attested fresh storage with current provisioning
  authority can enter PENDING. Approved legacy adoption goes directly to
  INITIALIZED. Restore, lockout and recovery never reopen initialization.

The design and AB matrix specify the checks for these three boundaries.
This clarification preserves PROPOSED status and grants no execution rights.
