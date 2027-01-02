# F-01 authentication executor validation

FIX-02.3D.24Q3.5C.8 | Role lab | Database role installed | F-01 open

The five service logins could not assume either executor. Only the runtime
login obtained readiness version 4 in both schemas. The authentication lookup
was absent. These results cover role provisioning and access boundaries.

## Evidence and scope

- Repository revision `e0cda92ec5f0664eb57740e269ec2c95730c4390`.
- PostgreSQL 16.16, isolated ctm_role_validation, loopback TCP port 55433.
- Fresh ctm_p03_install and upgraded ctm_p04_upgrade, both owned by ctm_owner.
- Control ctm_p04_control.sentinel retained marker 4104.
- Evidence comes from the operator's console summaries for FIX-02.3D.24Q3.5C
  runs below. No raw credentials, principal records or verifier values included.
- [Design](../../PRINCIPAL-AUTHENTICATION-DESIGN.md) and
  [acceptance matrix](PRINCIPAL-AUTHENTICATION-TEST-MATRIX.md).

Migration SHA256 values checked against the source and both ledgers

| Version | SHA256 |
| --- | --- |
| 0001 | 388dfdb1e6f3df2b606e75159c9ec04a9bb4aa35b5aa89edd2912608feede479 |
| 0002 | 1aebac7ada7bfbb44871bb3ed61a1f6a1f9100ecea4e4729a9d8ccaa4abbc6f3 |
| 0003 | 7658cace91df5eecafaf171e48b2940e61f69a88156404b03a0d61f79c3925c4 |
| 0004 | fdd90c7a1f892285125008c86b9f299836038e19a4f5aeee83f249661fded25c |

## Role and access

ctm_exec_authentication has NOLOGIN, NOINHERIT, NOSUPERUSER, NOCREATEDB,
NOCREATEROLE, NOREPLICATION and NOBYPASSRLS. No password or memberships.
Each application schema grants USAGE and principal column SELECT for
principal_id, name, role, tenant_id, token_sha256 and disabled.
No grant option, table-wide SELECT, created_at access or schema CREATE.
The executor had no USAGE, SELECT or UPDATE on the ten sequences per schema.

Ambient rights observed during provisioning included database CONNECT and
TEMP and public schema USAGE. Nine legacy functions per application schema
retained PUBLIC EXECUTE after rollback. No lasting revocation was applied.

## Run history

| Run | Result | Observation |
| --- | --- | --- |
| C.1 | PASS | Read-only baseline and lookup name available |
| C.2 | PASS | Temporary executor, no memberships, ownership or explicit ACL dependencies |
| C.3 | FAIL | C3-10 membership options differed from the harness expectation |
| C.3-R1 | PASS | Checked initial and final options separately. Drift and conflicts rejected |
| C.4 | PASS | Six individual projections and a combined zero-row read per schema |
| C.5A | FAIL | N09 returned 42883 on the original search path |
| C.5A-R1 | PASS | Verified helper resolution. 24 SELECT denials and four positive controls |
| C.5B | PASS | 28 write, structure and delegation denials with 42501 and four controls |
| C.5C | FAIL | Independent ledger comparison used a shadowed reference after rollback |
| C.5C-R1 | PASS | Isolated test variables. 12 switch denials, 18 temporary revocations and 336 effective privilege checks |
| C.6 | FAIL | Precommit sequence check raised 42809. C.6-R1 verified role absence before retry |
| C.6-R1 | PASS | Checked sequence OIDs individually. Commit, independent postcheck and read-only repeat passed |
| C.7 | PASS | Five separate service TCP sessions, forced rollbacks and independent comparison |

Successful temporary runs C.2 through C.5C-R1 restored the baseline.
C.5C-R1 used session authorization inside the administrative transaction.
Its catalog checks cover seven identities, twelve functions, two schemas
and two privilege states. C.6-R1 persisted the executor and its grants.
C.7 verified unchanged roles, ACLs, data, sequences and control after testing.

## TCP observations across both schemas

| Login | Switch denied | Principal denied | Ledger denied | Readiness |
| --- | ---: | ---: | ---: | --- |
| ctm_runtime_login | 2 | 6 | 4 | version 4 twice |
| ctm_usage_writer_login | 2 | 6 | 4 | 2 denied |
| ctm_grant_admin_login | 2 | 6 | 4 | 2 denied |
| ctm_worker_login | 2 | 6 | 4 | 2 denied |
| ctm_collector_login | 2 | 6 | 4 | 2 denied |

The 68 denials comprise 10 role switches, 30 principal projections,
20 ledger projections and 8 readiness calls. The two successful calls
were runtime readiness controls. Projections requested zero rows.
Runtime had schema USAGE and reached the relation privilege check.
The other four logins were denied at schema resolution. Catalog checks
also found no direct principal table or column rights for these callers.

## Matrix coverage and remaining work

- A01 and A02 have role attribute, membership and service switch evidence.
- A03 is blocked pending installation and ownership review of the lookup.
- A04 has disposable conflict evidence from C.3-R1. Retain the distinction
  between the drift harness and the final installation path.
- B01 and B02 have projection evidence from C.4 and C.5A-R1.
- B03 has write, delegation, sequence, schema and ambient ACL evidence.
- B04 remains partial. Exercise direct reads with schema USAGE isolated
  for the four restricted logins and the readiness executor in a disposable
  fixture before accepting the entire case.

These are observations, not a sign-off on the 52 acceptance cases.
Per-case timing and reviewer records are incomplete in the supplied logs.
No authentication lookup, API freshness, cache replacement, deployment
or production acceptance is established by this report.
