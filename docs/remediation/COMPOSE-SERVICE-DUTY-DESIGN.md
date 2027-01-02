# Compose service duties and database access

FIX-02.3D.24Q3.5D.2B.3C.5E.3D.5B.2 | F-01 | Contract v1 | Proposed

This document defines Variant C for review. It grants no privileges and activates
no deployment. All 18 offline cases passed. [ADR-003-D](decisions/ADR-003-D-provenance-based-configuration-binding.md)
records the alternatives and remains proposed.

## Decision and scope

Reviewers approve the expected duties separately from the configuration being
checked. A validator compares each observed consumer to that inventory before
it accepts an identity. A shared YAML key proves a shared declaration. It
cannot establish who logged in or which operations the database permits.

Apply this contract alongside the [Compose source design](COMPOSE-RUNTIME-VALIDATION-DESIGN.md),
[database privilege design](DATABASE-PRIVILEGE-DESIGN.md),
[runtime manifest](RUNTIME-LOGIN-MANIFEST-DESIGN.md) and
[ADR-003-C](decisions/ADR-003-C-static-runtime-login-mapping.md).
The runtime manifest still binds only the approved runtime target. Keep the
other duties outside that manifest. Helm and production activation require
separate evidence.

## Evidence boundary

The tracked baseline is 1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2.
Two local binding candidates supplement it. The following SHA256 values
identify the inputs and observations used for this proposal.

| Evidence | SHA256 |
| --- | --- |
| Compose Git blob bytes | 955acc5f14343d774ee0f1bf1c77ea21e751799078008fe95e38270cb70bccf6 |
| 3D.5A binding module | a15cd1273d050a2f7ccd05de25db9c7b9fba517a7aa18cabc581361080d1f2aa |
| 3D.5A binding tests | 8eaa42eafe94bedb9551426b0fd29bad9239f9a252c5c76ee96d0e4941d35b81 |
| 3D.1 declaration inventory | b48e125b3318e272a68832f0fe59188d6b4aa919373b131b006fa037f8cb23a5 |
| 3D.5B.1B corrected branch inventory | c2787cc3b376a4a3d152dd44f0f71d21459901093d23a3429ab33f785536ebf9 |

3D.5A retained eight paths to one CTM_DATABASE_URL key at line 11, column 5.
Six service bindings passed the structural test. Worker and simulator each
have one additional SAME_ORIGIN path. The run consumed 726 of 100000 visits.
The 168 tests cover earlier stages. They do not establish duty compliance.

Use 3D.5B.1B for command attribution. The earlier scan associated later CLI
branches with simulator. The seed command contains simulator as an argument.
The simulator branch calls serve at cli.py line 86. Lines 90, 96 and 105-106
belong to three independent commands. Line 110 is outside the dispatch bodies.
The scan cannot establish indirect calls, activation, credentials or grants.

## Nine duties under review

The six service rows describe the application consumers in the inspected
Compose file. The database server is infrastructure. The three CLI rows apply
when those commands are invoked. They are outside the six-service count.
Login names in this table are lab references. Resolve each target separately.

| Entry | Kind | Database need | Reviewed boundary and remaining work |
| --- | --- | --- | --- |
| api | service | required | Runtime only, lab ctm_runtime_login. Review auth.py 50 and main.py 43-44, 108 and 606. Isolate startup provisioning. |
| worker | service | required | Lab ctm_worker_login. Check pooled jobs at worker.py 55 and 63 and the raw leadership connection at 35. |
| collector | service | required | Lab ctm_collector_login. Check cycle, adapter and store at collector.py 111, 151 and 159 plus the raw lease at 88. |
| migrate | service | required | Dedicated migration login. Review controlled owner assumption, migrate.py 47 and cli.py 58, 60 and 62. Restrict elevated authority to the migration window. |
| seed | service | required | Isolated initialization. Review cli.py 65-80 including bootstrap, optional demo data and allocation. Keep demo operations outside serving identities. |
| simulator | service | unresolved | Trace serve, imports, startup and indirect calls. If no access is needed, require forbidden and remove all database inputs before approval. |
| import-workbook | CLI | required | Controlled import. Review cli.py 90-91 and workbook/io.py 188 including downstream allocation. |
| allocate | CLI | required | Authorize the requested allocation scope at cli.py 96-97. A worker performing allocation does not authorize a CLI caller. |
| create-principal | CLI | required | Dedicated administrative path at cli.py 105-106. Review attribution and principal creation separately from usage grant administration. |

A duty describes authority for an operation. These rows impose no fixed count
of login roles. API workbook import and allocation are separate callers of
shared code. Review their principal checks independently of the CLI paths.

## Bootstrap and connections

API startup invokes bootstrap under a guard at main.py 41-44. Migration and
seed call it at cli.py 62 and 67. The helper can return at seed.py 84 and
conditionally calls ensure_principal at 87. Demo seeding has a separate early
return and principal loop at 95 and 161. Check the activation predicates and
effective permissions before changing these paths. Assign initialization to a
controlled provisioning operation. Block activation while a serving process
can perform unapproved provisioning. Never broaden runtime grants to make a
startup check pass.

At db.py 43 the default application context is system. Eleven direct calls
omit the role argument across seed, import, allocation, principal creation,
worker and collector. Principal.tx supplies its own context. Neither call form
proves a PostgreSQL login. Review pool creation at db.py 27 and raw connection
creation at 55 separately, even when both read the same setting. Verify the
session user, effective role, role transitions and relevant privileges for
each path. Include leadership and lease sessions in drift checks.

## Independent inventory contract

1. A deployment reviewer supplies a versioned inventory and an independently
   approved SHA256 pin through a protected channel. Keep the expected pin
   outside the observed Compose files, generated reports and runtime inputs.
   A matching digest alone cannot identify the approver.
2. Version 1 uses one UTF-8 JSON object per target, without BOM. Hash the exact
   approved bytes before parsing. Reject duplicate keys, unknown fields,
   malformed types, missing fields and unsupported versions. No silent defaults.
   This byte pin is distinct from the runtime manifest canonical digest.
3. Required top-level fields are version (integer 1), revision (positive
   integer), target (environment, cluster, database and schema labels),
   profiles (unique active profile labels), source_revision (reviewed Git
   commit), and entries (ordered array). Bind all fields to the approved
   deployment and reject a stale revision even with a matching historical pin.
4. Each entry contains kind (service or cli), consumer, command, duty,
   enabled (boolean), need (required, forbidden or unresolved), paths
   (unique pool or raw labels), and identity_ref (opaque approved mapping
   label or null). Use exact case-sensitive labels. Identify entries by
   kind and consumer. Reject duplicate entries, even if identical. Require
   one reviewed duty per entry. Validate command and entrypoint independently.
5. For required access, require a nonempty path set and an approved identity
   reference. For forbidden access, require empty paths and null identity.
   For unresolved access, keep empty paths and null identity pending review.
   Unresolved enabled entries block approval. Record disabled consumers and
   block unexpected activation. Validate each profile combination separately.
6. Resolve identity references against protected target-specific evidence.
   Record no passwords, URLs, token material or secret values in the inventory,
   diagnostics or repository. A different label can still resolve to the
   same login. Verify target identity and role OIDs under ADR-003-C.
7. Changes require a new revision, review, pin and regression. Invalidate
   prior evidence on source, profile, endpoint, role or mapping changes.
   Rollback requires a separately approved revision for the restored target.
   This proposal supplies no deployable inventory or approved pin.

## Evaluation and diagnostics

Use one visit budget for the complete invocation, including all input files
and duty processing. Preserve earlier parser, graph and binding errors.
Index by reviewed consumer and assignment origin. Charge every inventory,
path and reference traversal. Stop at the existing limit without partial
approval. Never derive the expected set from observed bindings.

Check all consumers, including those with no database declaration. Apply
the 3D.5A required-binding check only to the required subset after separately
examining forbidden, unknown and unresolved consumers. Preserve every
observed assignment for conflict checks. An unrelated local environment
does not by itself resolve an inherited declaration.

Replicas of one approved duty may share its binding. Different duties may
not share a login under v1. A shared origin across distinct duties requires
resolution before approval. Different origins also require comparison of
effective identities. Compare logins within the target cluster, including
raw and pooled paths. Review inherited privileges and assumption paths
separately. Never infer separation from different service or secret names.

For duty checks use the first applicable code in this order. Within a code
sort diagnostics by kind, consumer and location. Preserve all available
sanitized findings. Do not query a live target to complete an offline result.

| Priority | Code | Condition |
| --- | --- | --- |
| 1 | DUTY_INVENTORY_DRIFT | Untrusted, stale or invalid inventory, mismatched pin, target, profiles, activation or reviewed command |
| 2 | UNKNOWN_DUTY | Observed consumer lacks a reviewed duty or names an unsupported duty |
| 3 | AMBIGUOUS_DUTY | More than one assignment for a consumer, including duplicate entries |
| 4 | UNEXPECTED_DATABASE_BINDING | Forbidden consumer receives database input or any consumer uses an unapproved path |
| 5 | MISSING_DATABASE_BINDING | Required enabled consumer or required binding absent |
| 6 | CROSS_DUTY_LOGIN | Verified login shared across distinct duties |
| 7 | UNRESOLVED_SOURCE | Need, origin, indirect access, target mapping or session evidence remains unresolved |

An earlier structural failure retains its original code. Distinguish duplicate
JSON fields (invalid inventory) from duplicate entry records (ambiguous duty).
Report a structural pass separately from a duty failure or pending evidence.
Only a complete verified assessment can authorize activation.

## Acceptance cases

**D01-D18 passed offline** at `3d952791847aa5209d4c6a16b279ea1cfd16fc02`.
The [acceptance report](regression/F-01/COMPOSE-SERVICE-DUTY-ACCEPTANCE-REPORT.md)
records 51 configurations evaluated twice. D18 used committed Compose source
with synthetic review inputs. The expected refusal keeps activation blocked.

| ID | Input or condition | Expected outcome |
| --- | --- | --- |
| D01 | Two replicas of one duty with one approved binding and verified sessions | Accept |
| D02 | Distinct duties with distinct verified logins and approved paths | Accept |
| D03 | Two declarations for one required binding with equal bytes | MULTIPLE_BINDINGS |
| D04 | Additional unknown service without a database key | UNKNOWN_DUTY |
| D05 | Identical duplicate entry for one consumer | AMBIGUOUS_DUTY |
| D06 | Required worker binding absent | MISSING_DATABASE_BINDING |
| D07 | Simulator confirmed forbidden but still inherits URL | UNEXPECTED_DATABASE_BINDING |
| D08 | Enabled simulator need unresolved | UNRESOLVED_SOURCE |
| D09 | API and worker share one verified login | CROSS_DUTY_LOGIN |
| D10 | Different secret labels resolve to one login across duties | CROSS_DUTY_LOGIN |
| D11 | Common origin without effective session evidence | UNRESOLVED_SOURCE |
| D12 | Unapproved raw connection on a forbidden path | UNEXPECTED_DATABASE_BINDING |
| D13 | Raw lease identity unverified despite a verified collector pool | UNRESOLVED_SOURCE |
| D14 | Stale pin, changed profile or unreviewed activation | DUTY_INVENTORY_DRIFT |
| D15 | Changed command or administrative CLI substituted for seed | DUTY_INVENTORY_DRIFT |
| D16 | One extra visit beyond the cumulative limit | GRAPH_VISIT_LIMIT |
| D17 | Unknown consumer and missing required binding at duty stage | UNKNOWN_DUTY in either order |
| D18 | Current six-service evidence with trusted synthetic inventory | Structural pass, activation blocked by UNRESOLVED_SOURCE pending simulator and session review |

For D18, evaluate the unresolved evidence with a trusted synthetic inventory.
An absent trusted inventory at the actual approval gate fails priority 1.
Keep the existing Compose file unchanged during this evaluation.

## Follow-up

Review indirect simulator access, bootstrap conditions, CLI authority and the
deployment-specific role graph.
Verify effective identities, pooled and raw sessions and cross-file provenance
before deployment review. F-01 remains open.
