# ADR-003-C - Deployment-specific static runtime login mapping

> Historical design record. What the application does today is in the [decision index](README.md).

FIX-02.3D.24Q3.5D.2B.3C.1 | Option C selected | Implementation and C04 verification pending

Base revision `765f0f0782be82af7b92a1249698d5a6a3122577`.

## Decision

Each installation binds exactly one approved database login to the
`ctm_runtime` capability for `ctm_authenticate_principal(text)`. A controlled
installer derives the binding from a reviewed, versioned deployment manifest.
The function uses a static binding. No mutable mapping table is required.
Replicas may share this login. Multiple simultaneous runtime logins for one
installation require a separate design decision.

The login identifies the calling service. The principal lookup identifies
the application user. A valid service binding never grants a principal role,
tenant scope or producer authorization by itself.

This decision refines the mapping requirement in
[ADR-003-B](ADR-003-B-database-backed-authentication.md). Its freshness,
error handling and sensitive-write requirements continue to apply.
The [function contract](../PRINCIPAL-AUTHENTICATION-DESIGN.md) and
[privilege design](../DATABASE-PRIVILEGE-DESIGN.md) remain in scope.

## Evidence and limits

D.2B.3B exercised 44 calls in two disposable fixtures using the fixed lab
login. Twelve returned the expected principal, 22 returned zero rows and
ten were denied after temporary execution grants were withdrawn.
M05 distinguished session identity from the effective role. M06 removed
effective runtime membership. M07 added a second member. That member
received no identity and the approved login remained usable.

M07 did not supply conflicting mappings for the same installation.
The lab function checked a fixed name and effective membership. It did
not implement a manifest validator or detect same-name role replacement.
The observations cover controlled session authorization, not independent
TCP acceptance of an installed lookup. C04 remains open.

## Manifest and validation

- Identify the intended environment, database, trusted schema, runtime
  login, capability, executor, exact function signature and template revision.
  Bind the review to the canonical manifest digest and target identity.
  Keep passwords, tokens, token digests and connection strings out of it.
- Validate the complete effective configuration after deployment overrides.
  Reject duplicate keys at parse time, duplicate entries even if identical,
  conflicting sources, missing values, ambiguous targets and unknown fields.
  Never choose the first entry, merge conflicting values or fall back to
  the lab login, owner, migrator or a caller-provided identity.
- Require exactly one mapping for the target. Resolve identifiers exactly
  against the target catalog. Reject truncation, unexpected normalization,
  untrusted schemas and mismatched target provenance. Use safe identifier
  quoting and separately bound or safely quoted literals during generation.
- Verify login status, role attributes, membership options, effective
  privileges and transitive assumption paths against the reviewed role graph.
  Reject elevated authority, unexpected memberships, delegation and paths
  into owner, migrator or executor roles. Validate the dedicated executor
  and the principal key and column privileges before installation.
- Resolve the login and capability object identifiers on the target. Record
  them in protected installation evidence alongside the approved names.
  Never copy catalog identifiers between clusters. A replacement under the
  same name requires explicit revalidation and controlled rebinding.

## Installation and runtime

1. Serialize provisioning for the target. Validate before mutation and
   recheck the inputs and catalog immediately before commit. Abort on drift.
2. Install the schema-qualified SECURITY DEFINER lookup with a static
   query, explicit four-column result and fixed search path in the order
   pg_catalog, trusted schema, pg_temp. The owner is ctm_exec_authentication.
   Revoke PUBLIC execution. Grant only the reviewed runtime capability
   among services, without delegation. Withdraw temporary CREATE rights.
3. Compare the stored definition, owner, signature, settings and effective
   ACLs with the approved candidate. Commit atomically only on agreement.
   An identical repeat must preserve object identity and privileges.
   Reject unapproved differences instead of silently replacing objects.
4. Before principal resolution, require the exact approved session_user,
   matching target-local login and capability identities and effective
   runtime membership. A missing or mismatched binding yields no identity.
   Neither current_user, CTM settings, HTTP fields nor simple possession
   of EXECUTE establishes caller identity. Keep direct table access denied.
5. Check the deployed path over independent TCP connections. A connection
   pool or proxy must preserve the approved database session identity.
   Verify this for each topology before enabling traffic.

## Drift, rotation and recovery

Compare protected deployment evidence with live catalog state at startup,
before traffic activation, after role or configuration changes and on a
scheduled reconciliation cycle. Record the check time and result. Define
the maximum check age and detection interval before release. A periodic
check alone cannot guarantee immediate detection between checks.

On invalid, unavailable or stale validation, block activation or suspend
authentication traffic for the affected deployment. Emit a sanitized
operational alert. Treat infrastructure or integrity failure as unavailable
under ADR-003-B. Never authorize from a cached principal or legacy fallback.
Do not infer that a failed rollout invalidates an existing live function
automatically. Enforce the traffic gate independently of the DDL rollback.

For login replacement, drain old sessions, validate the replacement,
apply a single reviewed binding and reconnect pools. Verify that only the
new login succeeds. Credential rotation retaining the same role still
requires connection verification. For recovery, revalidate the last approved
manifest against the current target before restoring it. Keep traffic
closed if the previous binding is no longer valid.

## Acceptance and alternatives

Retain [C04](../regression/F-01/PRINCIPAL-AUTHENTICATION-TEST-MATRIX.md)
and distinguish two test layers in a follow-up matrix revision.

| Layer | Required evidence |
| --- | --- |
| Configuration | Missing, duplicate, contradictory and wrong-target mappings stop before mutation. No candidate becomes active. Verify the traffic gate with an existing installation too. |
| Runtime | With equivalent execution rights, only the approved session resolves the fixture. Verify missing membership, extra member, role replacement, context changes and unknown sessions. |
| Recovery | Verify unchanged baseline on rejection, idempotent repeat, stale validation handling, rollback, controlled replacement and independent TCP results. |

An invalid configuration has no valid lookup candidate to call. Record
installation rejection and runtime denial as separate observations.
Review the amended criteria explicitly before closing C04. The original
matrix and historical results remain unchanged by this document.

A universal hard-coded login would couple all deployments to one name.
A dynamic registry would support multiple live mappings but require
additional administration, integrity controls and lifecycle tests.
Option C accepts controlled redeployment when the approved login changes.

No database change, deployment, matrix amendment or F-01 closure is
authorized by this record.
