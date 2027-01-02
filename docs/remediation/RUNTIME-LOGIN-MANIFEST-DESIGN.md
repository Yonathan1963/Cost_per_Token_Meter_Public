# Runtime login manifest v1

FIX-02.3D.24Q3.5D.2B.3C.5B | Proposed design | F-01 | No activation

References: [ADR-003-C](decisions/ADR-003-C-static-runtime-login-mapping.md),
[authentication design](PRINCIPAL-AUTHENTICATION-DESIGN.md) and
[C04 supplement](regression/F-01/PRINCIPAL-AUTHENTICATION-TEST-MATRIX.md).
Source baseline 300aa650148b3fcb3543a7370605110b60e8163f.

## Scope and evidence

5A scanned 65 committed files. Compose shares an anchor across migrate,
seed, API, worker and collector. Helm API, demo, migration and worker
templates reference a common database helper. Bootstrap and CI show
login and ownership configuration. Both pooled and raw Python connections
use settings.database_url. No runtime, lookup, session or mapping markers
were reported by the scan. Live identities and override precedence remain
unverified. Shared configuration warrants tracing every consumer.

## One document per target

Illustrative P03 input only. The inventory labels and template revision
are examples without approval. P04 needs a separately approved document
for ctm_p04_upgrade even when its database login is the same.

```json
{
  "version": 1,
  "environment": "role_lab",
  "cluster": "lab_primary",
  "database": "ctm_role_validation",
  "schema": "ctm_p03_install",
  "login": "ctm_runtime_login",
  "capability": "ctm_runtime",
  "executor": "ctm_exec_authentication",
  "function": "ctm_authenticate_principal(text)",
  "template_revision": "lookup_v1"
}
```

All ten keys are required exactly once. No other fields are allowed.
The target key is (environment, cluster, database, schema). One API
login per target. Multiple API replicas consume the same declaration.
No mapping table, per-request selection or implicit default.

## Candidate validation in order

1. FORMAT. Limit input to 4096 bytes of strict UTF-8 without BOM.
   Require one flat JSON object. Reject duplicate decoded keys at parse
   time, including escaped equivalents, before dictionary construction.
   Reject trailing documents, arrays, nested values, nulls and nonfinite
   numbers. Version is integer 1 only. Reject booleans and floats.
2. FIELD. All other values are strings. Function, capability and executor
   must equal the example constants. All strings except function must
   fully match [a-z][a-z0-9_]{0,62} in ASCII. No folding, trimming,
   truncation or coercion. Reject reserved system schemas including
   pg_* and information_schema, public and unapproved targets.
3. SOURCE. Require a complete source inventory including overrides.
   Detect repeated declarations before merging even when values agree.
   Reject conflicting, unresolved, missing or opaque identity sources.
   Retain origin labels through rendering. A reference to a single
   declaration is allowed. Recheck the effective target and login.
4. APPROVAL. Canonical bytes are the UTF-8 encoding of Python
   json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(',', ':'),
   allow_nan=False) without a terminating newline. Compare lowercase
   SHA-256 hex with a protected independent approval record keyed by
   target. That record also pins release provenance, template revision
   and template byte digest, expected role graph and cluster identity.
   Verify artifact origin and bytes independently. Reject self-approval.
5. TARGET. Verify the actual server against trusted deployment inventory,
   including cluster identity, database, exact schema and ctm_owner
   ownership. Reject untrusted CREATE paths. Resolve login and capability
   by exact name and compare local OIDs to protected target evidence.
   First enrollment requires independent review of observed identities.
   Never import OIDs from another target or silently refresh mismatches.
6. GRAPH. Verify LOGIN, restricted attributes, expected membership edges
   and SET, INHERIT and ADMIN options, effective privileges and transitive
   paths. Reject elevation, delegation, unexpected members and access to
   owner, migrator or executor roles. Verify the NOLOGIN executor, unique
   principal digest key, schema USAGE and only the six approved SELECT
   columns. Reject direct service access to principal.

Return the first failing stage code and a fixed reason code such as
DUPLICATE_KEY, UNKNOWN_FIELD, MULTIPLE_BINDINGS, DIGEST_MISMATCH,
OID_CHANGED or UNEXPECTED_EDGE. Log approved target labels and stage
only with sanitized reason and correlation ID. Never echo input, secret
values, token hashes, connection strings or raw database exceptions.

## Deployment adapters

| Adapter | Required evidence before activation |
| --- | --- |
| Compose | Trace raw files, anchors, merges, profiles, env files, interpolation and CLI overrides. Compare resolved API settings to approval. Trace migrate, seed, worker and collector separately. Reject shared runtime credentials across distinct duties. |
| GitHub CI | Separate bootstrap ownership, migration, test runner and API credentials. Review workflow, job, step and service settings including environment-file updates. An owner test connection cannot certify runtime isolation. |
| Helm / Kubernetes | Inspect chart defaults, values files, setter flags, rendered workloads, post-render changes and admitted pod specs. Resolve env, envFrom and secret references through trusted metadata. Verify API, demo, migration, worker and collector separately for each supported pooler and external database mode. |
| Python | Trace effective configuration for each process, pool and raw connection. Require fresh TCP evidence for the API login across replicas, proxy routes and pool reuse. Reject routing that substitutes a shared database identity. |

Use synthetic settings for rendering tests. Keep credentials outside
the manifest and evidence. Missing adapter evidence blocks activation.

## Installation and runtime gates

Serialize by target and validate before mutation. Bind the reviewed
snapshot to the installation. Quote identifiers and literals separately.
Use a static schema-qualified SECURITY DEFINER lookup owned by the
executor with path pg_catalog, trusted schema, pg_temp. Remove PUBLIC
EXECUTE and temporary CREATE. Only the runtime capability receives
service EXECUTE without delegation. Verify body, signature, four TEXT
outputs, settings, owner and effective ACLs. Recheck all inputs and
catalog identities before atomic commit. Abort on drift. An identical
repeat preserves identities, ACLs and ledger. Leave 0001-0004 unchanged.

Require session_user to match the approved login name and local OID,
the capability name and local OID to match, and effective membership
to hold. Effective role and CTM context cannot substitute for identity.
For executable calls require zero rows on an unauthorized binding.
Record SQL permission denial separately. Verify positive and negative
controls with the same active synthetic principal in independent sessions.

Keep protected traffic closed until fresh independent validation succeeds.
Check before activation, at startup, on change and periodically. Suspend
on invalid, missing, expired or unavailable evidence even if an old
function remains. Alert and return sanitized HTTP 503 without cached
or legacy fallback. Drain old sessions on rotation or replacement.
Revalidate before restoration, including rollback to a previous binding.

## Acceptance and evidence

| Cases | Separate evidence for disposable P03 and P04 copies |
| --- | --- |
| C04.01-.06 | Approved baseline and rejected candidates on clean and installed targets, unchanged state on rejection |
| C04.07 | Concurrent provisioning, stale input abort and idempotent repeat |
| C04.08-.12 | TCP routing, membership loss, additional member, context independence and same-name replacements |
| C04.13-.16 | Drift, conflicting configuration, expired validation, cutover and recovery including a denied request after recovery |

Record each variant, target, stage, expected and actual outcome, evidence
reference and independent cleanup result. Preserve failures after cleanup.
Timed cases remain BLOCKED until detection, suspension and maximum
evidence age limits are approved. Historical M07 covers a second member
only. All 16 supplemental variants remain NOT RUN under this design.
C04 stays open pending execution and review. This document installs nothing.
