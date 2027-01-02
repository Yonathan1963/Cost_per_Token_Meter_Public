# F-01 readiness validation report

FIX-02.3D.24Q2.8 | Role lab only | Repository revision
`c561cf425c8c135c528f32cd54c2ddcccf62f27e`

## Scope

This report summarizes the recorded console results for Q1 and Q2.3-Q2.7.
Q2.1 and Q2.2 documented and versioned
[ADR-003-A](../../decisions/ADR-003-A-readiness-execution.md).
See the [privilege design](../../DATABASE-PRIVILEGE-DESIGN.md).
The tests used the isolated PostgreSQL 16.16 role lab on loopback port 55433,
with fresh installation P03 and upgraded installation P04. Both had
migrations 0001-0004. These are separate results from the historical
validation and the 141-test regression baseline.

## Results

| Step | Evidence | Result |
| --- | --- | --- |
| Q1 | Temporary helper ACLs, one allowed and 19 denied calls per schema under SET LOCAL ROLE. Original ACLs restored. | PASS |
| Q2.3 | Temporary NOLOGIN executor, no memberships, SELECT(version), maximum 4 and 75 denied probes per schema. Role absent after rollback. | PASS |
| Q2.4 | Temporary functions, fixed search paths, executor ownership, CREATE withdrawn. Eight denied function calls and 20 denied reads. Runtime returned 4 despite temporary version 999. | PASS |
| Q2.5 | Eleven synthetic cases in a separate schema. Role and fixture absent after rollback. | PASS |
| Q2.6 | Committed executor and functions in both schemas. Independent read-only repeat confirmed stable identities, ACLs, data, audit, sequences and control. | PASS |
| Q2.7 | Five distinct TCP sessions using service credentials. Two allowed calls, eight denied calls and 20 denied reads. Independent postcheck passed. | PASS |

Q1 tested existing context helpers. Q2.4 tested the new function with schema
USAGE temporarily granted to all five capabilities. Q2.6 granted permanent
service schema USAGE only to ctm_runtime in the lab. Its repeat exercised the
already-installed verification path. Function replacement remains untested.

## Synthetic edge cases

| Case | Observation |
| --- | --- |
| E01 | Empty register returned NULL. |
| E02 / E03 | Versions 3 and 5 differed from expected version 4. |
| E04 / E05 | A missing migration and a changed checksum each preserved maximum 4. The independent manifest comparison detected both deviations. |
| E06 | Intact history returned 4 and matched the manifest. |
| E07 / E08 | Missing ledger raised 42P01. Revoked column access raised 42501. Recovery returned 4 in both cases. |
| E09 | Temporary version 999 did not change the result of 4. Caller search path was restored. |
| E10 | Altered CTM settings yielded one allowed call, four denied calls and five denied direct reads. |
| E11 | Ten repeated calls returned 4. |

The scalar function cannot establish migration completeness or checksum
integrity. Keep independent manifest verification. The tests compared
values in the harness and did not verify HTTP readiness behavior.

## Committed lab configuration and TCP checks

The internal owner ctm_exec_readiness owns ctm_ready_version() in both
schemas. The function uses SECURITY DEFINER and a fixed search path with
pg_temp last. The executor has SELECT(version) on each ledger. PUBLIC has
no EXECUTE on the new functions. The following counts cover both schemas.

| TCP login | Function calls | Direct ledger reads denied |
| --- | --- | ---: |
| ctm_runtime_login | 2 returned 4 | 4 |
| ctm_usage_writer_login | 2 denied | 4 |
| ctm_grant_admin_login | 2 denied | 4 |
| ctm_worker_login | 2 denied | 4 |
| ctm_collector_login | 2 denied | 4 |

For the four non-runtime logins, schema access failed first. Catalog checks
independently confirmed the absence of EXECUTE. Q2.4 provided the separate
function-level negative controls with schema USAGE. Runtime could invoke
the function but could not read the version column or the full ledger.
The TCP postcheck found no change to roles, functions, ACLs, data or control.

## Remaining work

Nine legacy functions per schema retain PUBLIC EXECUTE. Review their
callers and effects before production exposure. Validate replacement,
pool reuse, application integration, remaining workload permissions and
recovery separately. Keep the committed lab fixture distinct from production
migrations. This report does not close P06 or F-01 or authorize deployment.
