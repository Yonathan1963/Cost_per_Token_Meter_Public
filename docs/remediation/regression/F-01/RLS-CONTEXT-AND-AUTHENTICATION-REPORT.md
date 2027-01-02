# F-01 validation of row visibility, pooled context and authentication

FIX-02.3D.24Q3.4F.1 | Evidence review | Security acceptance pending

Reviewed revision `eb70b6af5f0eebd161b06f585718a9ef29ec2054` on `main`.
This report summarizes the recorded Q3.4A through Q3.4E.2 runs and the
Q3.4E.3 assessment. It records no change to code, grants or migrations.

## Decision summary

Retain transaction-local context assignment for the tested pool paths.
Prioritize current principal validation before expanding runtime access.
All 208 context transactions passed. A separate authentication model
returned an inactive identity from a warm cache while a cold cache rejected
the same synthetic identity. A clean connection can still receive outdated
authorization information from the application.

## Q3.4A - Row-level security in the PostgreSQL 16.16 role lab

The synthetic fixture used forced RLS, temporary schema access and temporary
runtime SELECT. The harness used SET LOCAL ROLE. Twelve context cases over
six tables produced 72 exact result sets per phase, including a repeated
tenant A control. The sets matched before and after the function privilege
changes. Six worker table reads per phase were denied.

| Application context | tenant, app, api_key | usage_scope, usage_producer, usage_source_policy |
| --- | --- | --- |
| tenant_viewer or tenant_admin for A or B | Own tenant | Empty |
| tenant_viewer with absent or unknown tenant | Empty | Empty |
| Literal ingest for A | Both tenants | Empty |
| Tested operator, finance, auditor and system contexts | Both tenants | Both tenants |

Missing execution rights on ctm_is_global, ctm_role and ctm_tenant each
produced SQLSTATE 42501 in the dependency checks. The tenant B result
remained stable across the actor permission check. The outer rollback and
independent postcheck confirmed fixture removal and restoration of lab state.
These results describe fixture visibility under the specified grants.
Production access and authorization of caller-supplied data remain open.

## Q3.4B - Application boundaries

- In src/ctm/api/auth.py, Principal.tx maps ingest to system. The literal
  ingest row above therefore cannot predict the API path on its own.
- In src/ctm/api/main.py, both ingestion handlers use _resolve_keys.
  It fills missing identifiers. Consistency of a supplied tenant, app and
  key tuple requires separate verification. Review router_input's explicit
  system context against the data required by that endpoint.
- In src/ctm/db.py, tx sets ctm.role, ctm.tenant_id and ctm.actor locally
  within a transaction. Raw connections and application startup paths
  require separate assessment.

## Q3.4C and Q3.4D - Pool reuse

The committed db.tx implementation ran with dedicated psycopg_pool 3.3.4
pools and the runtime login over read-only TCP in ctm_role_validation.
Counts cover test transactions only. Auxiliary checks are excluded.

| Run | Normal completion | Controlled exception | SQLSTATE 22012 | Total |
| --- | ---: | ---: | ---: | ---: |
| Q3.4C sequential | 4 | 2 | 2 | 8 |
| Q3.4D parallel | 120 | 40 | 40 | 200 |
| Total | 124 | 42 | 42 | 208 |

Q3.4C retained one backend. Q3.4D used eight threads with 25 transactions
each. Four distinct tenant contexts were active together in the first
wave. Each original backend handled 50 transactions spanning all four
tenants. Checks found no residual nonempty role, tenant or actor values.
Connections returned idle after success and failure. Independent checks
reported unchanged roles, functions, ACLs, data and control objects.

The parallel run checked session context. It did not repeat the row
visibility matrix under load or exercise an external connection proxy.

## Q3.4E.1 and Q3.4E.2 - Identity freshness

The static review covered 41 source modules. authenticate caches a Principal
or None in a module dictionary for 30 seconds from insertion. Hits do not
extend expiry. The reviewed disable path updates principal.disabled.
No direct cache invalidation, size bound or periodic eviction was identified.
Memory growth was not measured. Deployment settings suggest multiple workers.
The effective process count was not measured.

The model executed the extracted authenticate function with a synthetic
request, a controlled monotonic clock, two independent dictionaries and
a simulated lookup. It performed ten simulated reads across seven cases.

| Case | Recorded behavior |
| --- | --- |
| E01 | Initial lookup followed by a positive cache hit. |
| E02 | After simulated deactivation, warm cache returned the identity and cold cache raised 401. |
| E03 | Positive hit at 29.999 seconds from insertion. Recheck at 30 seconds raised 401. |
| E04 | Negative entries expired independently at model times 32 and 60 seconds. |
| E05 | Prior role and tenant persisted until local expiry after the fixture changed. |
| E06 | A hit succeeded during simulated outage. At expiry the lookup exception propagated. Retry succeeded after recovery. |
| E07 | The renewed entry required a fresh lookup at the next expiry boundary. |

E02 and E05 are review findings. The remaining lifetime depends on when
the cached result was stored. The model establishes no hard end-to-end
revocation deadline under concurrent lookups. It simulated state changes
directly and did not invoke the administrative endpoint, real worker
processes, PostgreSQL authentication or HTTP error handling. It establishes
no actual cross-tenant disclosure or successful protected write.

## Q3.4E.3 - Recommendation for proposed ADR-003-B

Build on [ADR-002](../../decisions/ADR-002-usage-producer-authorization.md),
[ADR-003](../../decisions/ADR-003-database-role-separation-and-trusted-execution.md)
and [ADR-003-A](../../decisions/ADR-003-A-readiness-execution.md).

Prefer option C for review. Resolve current identity for each protected
request through a restricted database function. Avoid retaining principal
decisions across requests. Limit the proposed NOLOGIN executor to necessary
columns, fix the function search path, exclude PUBLIC execution and deny
direct runtime access to principal. Return only the required identity fields.
Keep producer authorization and tenant checks explicit for sensitive writes.

### Acceptance work before rollout

1. Specify the revocation boundary for new and in-flight requests. Test
   committed disable, role changes and tenant reassignment across workers.
2. Verify invalid credentials and unavailable identity storage separately.
   Confirm that protected work cannot proceed when validation fails.
3. Verify effective grants, alternate API paths and transaction-time producer
   authorization with synthetic tenants and explicit negative controls.
4. Measure latency, connection demand and failure recovery under expected load.
5. Record the decision separately. This report does not close F-01, approve
   a migration or authorize deployment.
