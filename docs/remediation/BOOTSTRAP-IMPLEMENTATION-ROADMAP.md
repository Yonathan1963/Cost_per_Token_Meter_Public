# Bootstrap implementation roadmap

PROPOSED | F-01 OPEN | 62 AB NOT RUN | No activation

Source commit `c23283497fce932c3f09f225dec373e7c5dbcddf`. Static observations from 4C.15H.15A and 15B.

- 15A SHA256 `d6d0f40b8a46722d0fce908998730bbc851b8bfbe6015e1ca9526cb16705a85d`
- 15B SHA256 `67f245912e3157f8de157766a3728a9b949a8f2d046368f0caf452d165e6f653`

See the [case register](regression/F-01/BOOTSTRAP-IMPLEMENTATION-GAP-ASSESSMENT.md) for primary references and candidate source locations. Priorities and owners below are proposals. No phase grants deployment authority.

## Priority 0. Establish the safety boundary

1. **H.8, application maintainers.** Trace API lifespan, CLI migrate and seed, and demo creation in `src/ctm/api/main.py`, `cli.py` and `seed.py`. Identify every caller of bootstrap and ensure_principal. Reuse preservation fixtures for active, mixed, disabled and empty legacy histories. Require an independent attempt observer as well as unchanged records. Do not remove the last recovery route before its replacement is proven.
2. **H.9, identity and API owners.** Agree on issuer, trusted time, withdrawal, lockout alerts and HTTP compatibility. Bind the existing provisioning and readiness decisions to independently sourced facts. Reject stray inherited bindings. Exercise two replicas, unavailable projections and stale caches. P9 only permits reservation review. S5 still requires a healthy serving process.
3. **H.10 and H.11, storage and security owners.** Agree on canonical scope, generation, external claim authority and ownership before proposing any migration. Review `migrate.py`, `db.py` and the ledger against a pinned release. Require a separate migration window and evidence of owner containment. Verify effective and delegated rights for each duty, including PUBLIC and independent administrator access. Block on ledger drift or ambiguous history.

## Priority 1. Prove transaction and recovery behavior together

4. **H.12, transaction owner.** After H.10 and H.11, connect initialization, status and retry checks to the authoritative transaction boundary. Require a distinct initialization grant. Serialize the scope and targets, recheck authority and commit operator, revision, consumption, operation and success together. Observe both arrival orders, one winner and zero loser effects. Reconcile an unknown commit before considering another attempt.
5. **H.13, recovery and operations owners.** Establish independent history and fence former writers before repair. Separate rotation, reactivation and receipt verification. Deny credential use before authenticated delivery. Exercise restored pending state, promotion, stale receipts, lost replies and unavailable audit channels. Permit bounded revalidation only after confirmed abort. Keep admission closed until recovery and withdrawal have positive and negative evidence.

## Priority 2. Integrate and independently accept

6. **H.14, release owner.** Review `docker-compose.yml` and `deploy/helm/cost-per-token-meter` against G0 through G7. Require successful prerequisites by default. Validate install and upgrade with both wait modes. Separate data seed from demo identity. Observe first allowed work, withdrawal and queued work across all producers. Preserve the newer ledger on rollback and reject incompatible images.
7. **H.15, independent reviewer.** Freeze candidate, environment, approvals and expected results before execution. For every AB subcase record the primary IDs, applicable variants, fixture, observer, effective identity, generation, actual result, redacted artifact digest and cleanup outcome. Reuse verified assertions only after checking their scope. A missing observer leaves the case inconclusive. A contradictory observation fails the case. Require a positive independent verdict for every subcase under the acceptance rule below.

## Stop and rollback

On drift, lost authority or ambiguous dispatch, stop new work and isolate the affected generation. Preserve evidence and debit history. Reconcile through an independently authorized reader. Resume only after fresh checks of every gate. Never infer rollback from a failed client exit. A prior image requires explicit compatibility and separate release approval.

## Evidence required before reuse (D02)

Keep separate records for the requirement, source lead, checked assertion, execution and verdict. Bind evidence to a commit, test location, variant and reviewer. The categories describe evidence scope and never promote automatically.

| Category | Minimum evidence |
| --- | --- |
| DOCUMENTED | A source requirement and its primary planning references |
| KEYWORD_CANDIDATE | Reproducible name match with search boundaries recorded |
| CALL_CANDIDATE | Located call and a traceable route toward the relevant component |
| ASSERTION_VERIFIED | Reviewer confirms the fixture, exact assertion, negative control and required observable effect |
| OFFLINE_VERIFIED | Reproducible offline result for the specified variant and candidate |
| INTEGRATION_VERIFIED | Independent observations of real adapter and storage effects in the approved environment |
| ACCEPTANCE_PASS | Independent verdict covering the full subcase and every required variant |

First compare existing initialization, provisioning, retry, status and readiness assertions with the register. Start with the nine search misses and inspect synchronization helpers and migration fixtures. Next separate the 31 name matches from executable assertions and review the 22 earlier leads, including the five Compose-only entries. Record reuse, extension or missing coverage with a reason before creating work. Zero detected runtime imports in 15B leaves dynamic wiring unverified.

## Decisions required before release (D03 and D04)

The following roles are proposed decision owners. Record the named approver, scope, decision version, expiry and withdrawal path before relying on an approval.

- H.9 and AB04c. The security policy owner decides the lockout readiness rule with the API owner. Operations must accept an independent alert channel and test delivery without exposing principal details. Until ratified, block rollout. Preserve the proposed otherwise-healthy readiness expectation for review.
- H.14. A failed prerequisite blocks progress. Only the release policy owner with security concurrence may authorize an independent G4/G5 data-only verification exception. Preserve the failed exit. Bind the verifier to the exact job, generation, inputs and durable outcome. A stale, mismatched, unavailable or failed verdict blocks release. Never redispatch solely on exit failure or extend the exception to other gates.
- H.13 and H.14. Require independent confirmation of the AB06f fence and AB08h rollback controls in the case register before enabling the next writer. Stop both admission and dispatch on ambiguous continuity.

## Independent acceptance rule (D01 and D05)

The current baseline remains 62 NOT RUN. Require 62 of 62 independent positive AB verdicts for one reviewed candidate. Include all shared AB03 and AB10 profiles identified in the register. Retain per-variant results and evidence. A failed required variant fails its parent. Missing or unreliable observations leave the parent inconclusive unless a failure is already known. NOT RUN, skipped, waived, failed and inconclusive outcomes all block acceptance. Closing a ticket does not change a verdict.

Freeze source, image, policy, schema, grants, topology, test harness and observer versions. On drift suspend acceptance and record the changed inputs. Rerun affected variants, their parent cases and dependent gates. Require a documented impact analysis and independent confirmation of unchanged applicability before carrying forward any other evidence. If scope is uncertain or a shared trust boundary, writer protocol or observer changes, rerun all 62. Preserve prior failures and link replacement evidence to the exact new candidate. Acceptance alone grants no deployment authority.

## Work allocation

| Package | Primary subcases | Count |
| --- | --- | --- |
| H.8 | AB02a, AB02b, AB03a, AB03b, AB03c, AB04c | 6 |
| H.9 | AB01c, AB04a, AB04b, AB05b, AB05d, AB05e, AB06a | 7 |
| H.10 | AB01d, AB01e, AB05c, AB08a, AB08b | 5 |
| H.11 | AB05a, AB12a, AB12b, AB12c, AB12d | 5 |
| H.12 | AB01a, AB01b, AB02c, AB06b, AB06c, AB06d, AB07a, AB07b, AB07d, AB07g, AB07h | 11 |
| H.13 | AB03d, AB04d, AB06e, AB06f, AB07c, AB07e, AB07f, AB08c, AB08d, AB08e, AB08f, AB08g, AB08h, AB11a, AB11b, AB11c, AB11d, AB11e, AB11f, AB11g | 20 |
| H.14 | AB09a, AB09b, AB09c, AB10a, AB10b, AB10c, AB10d, AB10e | 8 |
