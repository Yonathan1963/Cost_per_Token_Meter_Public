# Bootstrap seed, demo and rollout design

PROPOSED | F-01 OPEN | 4C.15H.14M | Documentation only

## 14M.1-4 | Basis and scope

Source commit 59e270da441ddd338a71fed4fc84188dafb11054.
Static inventory 6fd222640a292cb15d206f30f0b636eb0ebc671f4cb50e7061f1fe22647666b9.
The inventory found bootstrap calls in API lifespan and CLI migration and
seed paths. After YAML merges the Compose API, migrate and seed definitions
each contain a bootstrap key. The API waits for successful seed completion
in that document. Helm migration references post-install and pre-upgrade,
while demo references post-install and post-upgrade. These observations
cannot establish effective settings, hook order, secret values or live access.
A wait cycle is a risk to test. No incident or successful deployment is inferred.

Use [ADR F](decisions/ADR-003-F-bootstrap-lifecycle-and-recovery.md) and
[lifecycle](BOOTSTRAP-LIFECYCLE-DESIGN.md) as proposed constraints.
Preserve the [startup baseline](regression/F-01/BOOTSTRAP-BASELINE-REPORT.md).
Apply the [decision contract](BOOTSTRAP-DECISION-CONTRACT.md) to eligibility,
[persistent design](BOOTSTRAP-PERSISTENT-SCHEMA-DESIGN.md) to durable identity,
[privileges](BOOTSTRAP-PRIVILEGE-DESIGN.md) to execution duties,
[initialization](BOOTSTRAP-ATOMIC-INITIALIZATION-DESIGN.md) to the first operator
and [recovery](BOOTSTRAP-RECOVERY-AND-RECONCILIATION-DESIGN.md) to repair.
A conflicting or unapproved prerequisite blocks release.

## 14M.5-7 | Startup preserves accounts

API start, restart, scaling, readiness, schema migration and seed must never
trigger implicit operator bootstrap. Reject a bootstrap binding on a serving
workload even when empty, inherited, or supplied by an override. Unknown origin
blocks release. Reject legacy combined jobs with implicit account authority.
Verify source, rendered specification and effective runtime bindings separately.
Normal service logins cannot call initialization, recovery or receipt routines.
An application that merely ignores a supplied secret fails this boundary.

Compare a trusted restricted snapshot before and after each trial. Preserve the
complete identity set, tenant and role assignments, disabled flags, credential
equality, credential revisions, lifecycle revision, gate and issuance history.
Compare sensitive fields inside the verifier. Export bounded equality results
only. A positive login alone cannot prove preservation. Record attempted account
writes even if rolled back or skipped on conflict. Require zero attempts from
startup and seed. Separate concurrent approved administrative effects by
operation and revision. If attribution is uncertain, hold and investigate.

An active account remains usable under the same valid authorization. In a
mixed inventory retain both accepted and denied controls. All-disabled or
empty legacy inventories never justify a new operator. Route lockout to H.13
under independent authority. Unknown or inconsistent lifecycle status withholds
readiness. Do not select a lockout readiness policy here. Liveness stays separate.

## 14M.8-12 | Catalog authority, repeat and restart

Authorize a dedicated catalog identity only for a reviewed set of catalog
keys, columns and operations. No account, token, grant, lifecycle or audit
administration. Verify indirect rights through membership, routines and triggers.
Block execution until the allowlist and effective grants are approved. Never
reuse migrator, API or initializer authority. Require a verified compatible
installation and current exclusive writer before the first catalog transaction.

Bind the catalog operation to installation, approved dataset and version,
canonical content identity and immutable operation ID. Record attempt and
generation separately. Serialize contenders on that scope and catalog version.
Recheck generation and prerequisites under lock. An exact completed replay has
zero data changes and no second success. Changed content under the same version
is refused. A new approved version may change only allowlisted catalog fields.
Preserve local overrides or stop on conflict. A missing row in an already
completed version indicates drift and requires reconciliation.

Commit one catalog batch, checked row counts and a unique completion record
together. A local evidence failure aborts the batch. Keep demo batches separate
and keyed by approved dataset, interval and source so retries cannot duplicate
usage or meter samples. A failed demo batch cannot invalidate a prior catalog
commit. Independent failure evidence survives rollback. Lost commit reply
means HOLD. Consult durable outcome and independent deployment history before
any bounded retry. Only a confirmed abort with settled claim and budget permits
a new attempt. Do not repeat an accepted dispatch. Preserve completed migration
and initialization across seed failure. Failed prerequisite exits block dependants. Only the reviewed verification
exception in 14N.16 below may resolve a failed exit after confirmed commit.

## 14M.13-18 | Explicit demo lifecycle and local quickstart

Default to demo off. Require explicit selection, approved environment identity,
separate storage and network, synthetic inputs and bounded access. Reject
shared, production, restored or ambiguous targets. Verify isolation independently
of labels. An empty database is insufficient. Neither a demo flag nor a catalog
job grants permission to create identities.

A separately authorized provisioner may issue only approved demo identities
in a verified isolated installation. Bind the approved list, roles, tenants,
destination, expiry and expected revisions. Never grant lifecycle authority.
Use an independent non-operator demo login for positive access tests. Reject
real account collisions and preserve disabled demo accounts. Existing accounts
are never reset by seed. On repeat, validate the original approved set and
completion record. Hold unexpected drift. The demo data job has no principal
write rights. Keep simulator credentials scoped to ingestion with no database
or bootstrap binding. Block deployment until the selected delivery mechanism
and any inline token exposure have been reviewed.

Use scoped, revocable secret references with verified delivery. No reusable
default credential, token in arguments, rendered notes or logs. A changed
deployment secret is never a rotation approval. Test pre-rotated credentials
separately from an explicitly approved rotation. Keep the new issuance gated
until its exact receipt and preserve independent disabled state. Disable demo
by blocking access and stopping producers first. A separate authorized process
revokes demo access, invalidates sessions and verifies old credentials fail.
Withhold a regular release until containment is proven. Preserve accounts,
history and volumes. Do not delete, reset or convert storage automatically.

For a proposed local quickstart, one user-facing action selects an isolated
demo profile. The controller checks prerequisites and requests missing explicit
authority, then reports only bounded progress and a protected handoff reference.
The user completes the approved handoff before login. Missing authority stops
the flow. This is a proposed interaction, not a command available today.

## 14M.19-23 | One controller and an acyclic release order

| Gate | Required independent evidence | Block on |
| --- | --- | --- |
| G0 Admission | Approved profile, target, secrets, budget, writer generation and exclusion of old writers | Unknown or conflicting authority |
| G1 Storage | Database health, canonical storage and migration identity | Wrong target or unavailable database |
| G2 Schema | Successful migration exit, exact ledger, compatible schema and migrator containment | Drift, partial migration or elevated access remaining |
| G3 Identity | Authorized fresh marker and initialization, approved adoption, or verified existing lifecycle | Missing proof, copied state, unresolved issuance or history |
| G4 Catalog | Matching durable batch and successful seed exit or strictly authorized O01 exit substitute | Missing completion, conflicting dataset or unresolved failure |
| G5 Demo | Verified off and contained, or approved demo provisioning, handoff and completed data batches with O01 exit evidence | Ambiguous mode, missing proof or unresolved access |
| G6 Release | Recheck all gates, effective bindings, writer continuity and compatibility before admission | Stale evidence, mixed authority or unmet prerequisites |
| G7 Traffic | G7a readiness, G7b isolated access checks per replica, G7c admission | Missing, stale or inconsistent projection |

Gate evidence binds deployment ID, target, generation, artifact versions,
operation, revision, outcome and deadline. Independent status verification
must be available before serving. Neither G3 nor G5 needs the future API to
be ready. Use a protected out-of-band handoff. Test login during G7b through an
isolated probe before opening general traffic. No prerequisite may depend on
that probe. G6 permits controlled starts only. Require workers and collectors
to remain quiescent until release checks pass. Apply the simulator start and ingest rules in 14N.24 below. A failed probe blocks traffic
and background writes. Revoke stale admission on restart or generation change.

For Compose use a controller to check database health and each job exit plus
durable gate evidence. Do not trust an old exited container or dependency
ordering alone. Exclude implicit bootstrap from migration and seed together
with removal from the API. Check merged definitions, resolved overrides and
actual key presence without printing values. Check the image healthcheck
separately from service overrides. Restarts must revalidate current admission.

For Helm install or upgrade run a separate prerequisite release or pipeline
before submitting serving workloads. Provision its dependencies and authorized
secret versions before jobs need them. Order migration, identity, catalog and
optional demo explicitly. A post-install job required by the same release's
readiness is forbidden. Verify the rendered dependency graph for cycles and
record actual hook phases, weights, exit status and cleanup. Equal weights
must not decide safety. Waiting and non-waiting clients use the same controller
evidence. Submission or a client exit alone never satisfies a gate.

## 14M.24-27 | Upgrade, rollback and bounded failure

Drain and fence obsolete jobs, replicas and existing writer sessions before
schema changes. Every supported writer checks its current generation through
commit. Require affirmative compatibility for every mixed-version pair.
An old build with implicit bootstrap is excluded even if its healthcheck
passes. Rollback requires a fresh compatibility decision against current
ledger, lifecycle, gates, credential revisions and writer history. Never
downgrade evidence or revive old secrets. If rollback is unsafe, isolate
and escalate for an approved forward recovery.

Require finite job, lock, readiness and deployment limits, a trusted clock
and one independent atomic attempt budget shared across replicas. Use the
earliest applicable exclusive deadline. Missing or invalid limits stop G0.
Recheck after waits and immediately before dispatch. Timeout alone cannot
establish non-commit. Fence late writers, inspect independent outcomes and
do not launch dependants while uncertain. Retain sanitized IDs, stage,
bounded reason, revision, exit and timing. Never export raw exceptions or
secret material. Preserve evidence before any separately authorized cleanup
of owned disposable resources. No deletion of shared storage.

Resume only with fresh approval, matching target and verified writer history.
Revalidate earlier exits against durable evidence, including revision and
artifact compatibility. Reuse an earlier result only after explicit validated
association to this deployment. Start at the first unmet gate. If evidence
is missing or contradictory, remain on HOLD. A new controller must recover
the existing attempt budget and exclude its predecessor.

## 14M.28-32 | Acceptance boundary

See the [deployment matrix](regression/F-01/BOOTSTRAP-SEED-DEMO-AND-ROLLOUT-ACCEPTANCE-MATRIX.md).
All D cases and 62 AB subcases remain NOT RUN. Direct references establish
traceability only. Implementation, effective privileges, rendered workloads,
operational approvals and independent H.15 evidence remain open.

## 14N-R1 | Required controls and additional acceptance cases

### 14N.9 | D68, D69 | Observation window

Arm an independent observer before admission and keep it through last child exit or quiescence, cache convergence and final snapshot. Correlate deployment, replica, operation and transaction. Capture skipped and rolled-back attempts. Prove capture with an isolated rejected control outside measured counts. A gap or lost attribution makes preservation inconclusive and blocks release.

### 14N.10 | D70, D71, D72, D73, D74 | Configuration boundaries

Run each source independently for API, migration and seed. Include every replica and every job invocation. Reject forbidden keys before process launch, regardless of value. Require effective absence plus known provenance. A clean binding only passes this check.

### 14N.11 | D75, D76 | Cache barrier

Close access to the affected identity before committing disablement. Require an authoritative revision and per-replica eviction or fresh-load acknowledgement, including late joiners. Exclude stale replicas and old sessions throughout. Timeout keeps access closed. Test the active control independently.

### 14N.12 | D77 | Inventory classification

Distinguish a verified last disable from empty legacy storage without trustworthy history. Preserve the former and escalate lockout. Hold the latter for adoption review. Neither creates an identity. Lockout readiness policy remains open.

### 14N.13 | D78, D79 | Catalog serialization

Use one completion key per installation, dataset and version. Bind approved content and the winning operation to it. Under that lock, reject divergent content and a different operation claiming completion. Count one global completion and zero loser changes in the healthy race. If the incumbent aborts, revalidate before a successor. Do not equate equal data with authority.

### 14N.14 | D80, D81 | Version delta

Before applying a newer version bind the approved row keys, columns, old values and replacements. Compare inside the verifier. Require exact insertion and update counts, no deletion and unchanged unrelated rows. Reject the entire batch on a conflicting override.

### 14N.15 | D82, D83 | Provisioning replay

Test the provisioner independently of data seed. An exact completed request on unchanged inventory produces no issuance. On disablement preserve history, refuse new issuance, redelivery and gate release. Account repair needs separate authority.

### 14N.16 | D84, D85, D86, D87 | Commit and exit evidence

Distinguish confirmed outer abort, uncertain commit and durable success with a failed job exit. Never rewrite a failed exit. For the last case require separate reconciliation approval, matching independent history and a successful read-only verification job bound to this deployment. Apply O01 below exclusively to catalog or demo data job exits. Otherwise remain blocked. Never redispatch the committed batch.

### 14N.17 | D88, D89 | Target proof

Independently verify fresh storage, network and authority before provisioning. A restored copy stays excluded even when labels match. After prerequisites verify permitted non-operator access and refusal of a privileged action via a non-mutating authorization probe.

### 14N.18 | D90, D91, D92 | Rotation receipt

Bind authenticated receipt to issuer, installation, target, operation, delivery and credential revision. After rotation commit deny predecessor and keep successor gated. Accept one exact receipt, never clear disabled state. A duplicate cannot create another event or open another gate.

### 14N.19 | D93, D94 | Off profiles

On clean storage require zero demo bindings, accounts, samples and producers. For historical containment preserve records on isolated storage, remove effective bindings and revoke access and sessions. No automatic reuse for regular service. Missing containment evidence blocks release.

### 14N.20 | D95, D96 | Disclosure checks

For every D variant inspect source outputs, merged and rendered manifests, arguments, notes, job logs, exceptions and exported status in a restricted verifier. Use unique synthetic sentinels. Flag raw or encoded values and export only bounded findings. Missing capture yields INCONCLUSIVE. Never export the sentinel itself.

### 14N.21 | D97, D98 | Admission sequence

G7a verifies readiness on every intended replica. G7b uses a restricted probe route for positive and denied access controls. G7c alone authorizes public traffic and background effects after fresh evidence for both phases. Any probe failure closes admission. Neither prerequisite jobs nor readiness depend on G7b.

### 14N.22 | D99 | Wait profiles

D52 through D55 jointly cover the four operation and client-wait pairs. Each row runs only its stated pair. D99 covers both non-waiting operations. D120 and D121 are the respective waiting controls. D56-D59 and D100-D103 use all four profiles. Confirm independent controller progress under bounded delay regardless of client return.

### 14N.23 | D100, D101 | Dependency paths

Inspect job, secret, release and readiness edges before submission. A prerequisite secret or migration must never depend transitively on serving readiness. Verify progress with an acyclic control under the same deadlines.

### 14N.24 | D102, D103 | Background release

Allow simulator process start only in approved demo after G7a and only with independently enforced ingest suppression. Otherwise defer start to G7c. Workers and collectors must also defer start if quiescence cannot be enforced. Count leases, writes, ingestion and queued dispatches separately. Revoke permits upon drift.

### 14N.25 | D104, D105 | Writer handover

Verify a supported mixed pair with exactly one authorized writer generation. Enforce fencing through commit. Use independent history to detect any stale effect. Hold on missing proof even if the old client reports an abort.

### 14N.26 | D106, D107 | Partial rollback

After migration success and failed seed, keep the newer ledger and compare it with rollback requirements. Compatible code alone cannot satisfy G4. Block incompatible images and require forward recovery where needed.

### 14N.27 | D108, D109, D110 | Controller budget

Serialize final-slot acquisition in an independent durable budget by deployment and attempt. Debit once before dispatch. Never refund on timeout. Recheck trusted time, authority and fence after every wait and before dispatch. Lost time or withdrawn authority blocks new dispatch and requires containment of uncertain work.

### 14N.28 | D111, D112, D113 | Resume boundaries

Distinguish unavailable, revoked and newly issued replacement references. Resolve current authority independently of availability. Recheck all gates in order on resume. Stop again at each unmet prerequisite. Never infer approval from restoration.

## 14O-R1 | Proposed release controls

### O01 | D114-D119 | Catalog and demo batch exit

For G4 catalog and G5 demo data only, this rule governs 14N.16 and the exit checks on both platforms. Require durable matching completion and successful job exit by default. Keep the failed job and its dependants blocked. A new admission decision may substitute a successful read-only verification exit for that exit alone if the deployment policy owner approved a versioned exception and a separate reconciliation approver authorized this specific incident. Without both, deny. The verifier must have an independently authenticated identity, no write or delegation rights and no role in execution or approval. Require independent commit history and exact installation, deployment, gate, version, generation, operation, attempt, content, row counts and revision. Recheck validity, revocation and deadline immediately before admission. Preserve both exits and the decision. Reject ambiguity, never redispatch the mutation and recheck all remaining gates. No substitution for migration, initialization, identity provisioning, handoff or unresolved commit. Policy ratification remains open.

### O02 | D120-D121 | Helm control trials

Treat wait as a client option. The independent controller always observes durable gate evidence. For AB10d use the matrix profiles below. Record the operation, wait flag, bounded delay, client exit, verified completion and serving submission for each trial. A rejected graph has no submission. Never infer job completion from the client alone.

### O03 | D122-D126 | Routing and authentication evidence

For D11, D75, D76 and D94 record routing exclusion and credential rejection separately. A replica excluded from G7b must receive no general traffic. Test it only through an authorized isolated verifier path without restoring admission. Pair each previously accepted credential or session with a permitted synthetic control through the same reachable path. Require an authenticated decision trace at the intended revision. A timeout or unreachable path gives INCONCLUSIVE for authentication and blocks re-entry. For a stateless profile repeat a fresh request with the old credential and no session context. Record the session trial as inapplicable only with independently verified absence of session support. Never credit it as a pass. Before rejoining require acknowledged invalidation, authoritative revision, both probes and renewed G7 checks. Use a separate permitted identity in a contained fixture when demo is off.

### O04 | D127-D130 | Admission and withdrawal

For D33, D59, D97-D98 and D102-D103 retain negative trials and run a matched healthy release separately. Bind G7c to current generation and deployment. Observe first authorized traffic, worker and collector effects and demo ingest under controlled demand. No activity under healthy demand is insufficient. At generation transfer revoke admission and fence old producers through commit. Trace enqueue, dispatch and durable effects separately. Quarantine old queued work and reconcile in-flight outcomes before any new admission. No implicit retagging or automatic replay. Verify old permits remain rejected after complete revalidation and new G7c. Unknown ordering blocks release.

### O05 | D131-D136 | Budget across takeover

For D108-D110 bind one durable debit to deployment, gate, operation and immutable attempt ID. Persist the original generation and controller as provenance. A successor fences the predecessor and reads that same record. Check trusted time, approval and ownership at atomic debit and again at dispatch. A known pre-debit refusal costs zero. After debit retain the charge even if dispatch is refused. When acknowledgement is lost hold all dispatch until independent budget and dispatch history establish the outcome. Never debit or dispatch that attempt twice. A confirmed non-dispatch may proceed only as a new authorized attempt within remaining budget. Unresolved effects remain on HOLD.
