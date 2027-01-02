# Migration 0003 — usage source ownership

FIX-02.3B.7 · 19 December 2026 · Local verification report · **F-01 remains open**

**91 schema and upgrade checks passed. All 17 existing tests passed with migration 0003.** The candidate adds storage for usage evidence. Existing billing still consumes the original intervals. This result does not establish that duplicate charges have been corrected.

## Tested state

| Item | Value |
| --- | --- |
| Application | Cost per Token Meter 0.1.1 |
| Base commit | `10f311bad41a6ad8972eb4922cbd08fb512ab70f` |
| Local addition | [0003_usage_source_ownership.sql](../../../../db/migrations/0003_usage_source_ownership.sql), untracked throughout verification |
| Candidate SHA-256 | `7658cace91df5eecafaf171e48b2940e61f69a88156404b03a0d61f79c3925c4` |
| Host | Windows 11 Pro, PowerShell 5.1, isolated Python 3.12.10 environment |
| Database | PostgreSQL 16.16, dedicated ctm_regression instance, non-superuser ctm_regression_runner |
| Evidence | Operator console results from FIX-02.3B.1 and FIX-02.3B.3 through FIX-02.3B.6 |

The [design](../../F-01-IMPLEMENTATION-DESIGN.md) and [ADR-001](../../decisions/ADR-001-usage-source-ownership.md) describe the intended end state. The [baseline reproduction](baseline-reproduction/REPRODUCTION-REPORT.md) and [17-test reference](../baseline/BASELINE-REGRESSION.md) remain separate records.

## What changed

- Scope and policy storage binds tenants to applications and key references. Two additional unique indexes on app and api_key support composite foreign keys. Native GiST range exclusion prevents overlapping validity periods within a scope. No extension installation was required.
- The policy trigger permits a prospective end date on an open policy with a reason and records the actor and time. Single-source mirrors and required event feeds have distinct constraints.
- Observations, conflicting deliveries, event identities, claims, coverage revisions, resolution decisions and input links can be stored separately. Forced row-level security applies to the eleven new tables.
- The migration does not infer owners for legacy data, switch consumers, publish corrected rates or change the invoice finalization path.

## Results and counting rules

| Step | Evidence | Passed | Failed |
| --- | --- | ---: | ---: |
| FIX-02.3B.5A | Scope 6, policy 9, feed 5, policy closure 7, CTM role context 12 | 39 | 0 |
| FIX-02.3B.5B | Observations 14, events 10, coverage 7, resolution lineage 11 | 42 | 0 |
| FIX-02.3B.5C | Populated upgrade, induced failure, recovery and repeat application | 10 | 0 |
| FIX-02.3B.6 | Existing unit tests | 9 | 0 |
| FIX-02.3B.6 | Existing integration tests | 8 | 0 |
| **Total** | **91 technical checks and 17 pytest cases** | **108** | **0** |

The initial dry run, file checks, database identity checks and cleanup checks are excluded from 108. A negative case passed when the expected SQLSTATE was returned or the operation affected zero rows as specified. These counts do not represent execution of the [37 F-01 matrix cases](F-01-TEST-MATRIX.md).

### Installation and integrity

| Step | Temporary schema | Verified result |
| --- | --- | --- |
| 4 | `ctm_b4_8f589caf98f741368497169ed91c6408` | Versions and checksums 0001–0003, 11 tables with forced RLS, 23 policies, exclusion constraint, closure trigger and two reference indexes. Repeat preserved the ledger and table identities |
| 5A | `ctm_b5a_2eb75fd2ba2049abb95b68ff3a9cb6a5` | Full, partial and open-ended overlaps returned 23P01. Adjacent windows and another scope succeeded. CTM read and insert rules matched expectations |
| 5B | `ctm_b5b_508e93345d674cd3a3de58475081e43e` | Two producers could claim one event. Duplicate membership, invalid references, missing proof and correction forks were rejected. A hold retained both input links |
| 5C | `ctm_b5c_449ee3e2a71c4b9888a083499b502d4f` | A synthetic overlapping draft and a separate final invoice survived the upgrade unchanged. All eleven new tables remained empty |
| 6 | `ctm_test_b947b98a` | Normal pytest fixture, committed migration ledger verified through a second connection, 17 passed, no skips, exit code 0 |

Steps 4 and 5A–5C redirected the runner connection into an outer rollback transaction. Each independent postcheck passed. Step 6 used the regular fixture teardown. Its postcheck found only public among user schemas and no public tables. The working tree still contained only the untracked migration.

### Upgrade recovery

Step 5C captured the contents of 33 pre-existing tables, including the audit log, and tracked the migration ledger separately. A temporary name collision on usage_resolution_input forced SQLSTATE 42P07 late in 0003. Before removing the simulated collision by savepoint rollback, the runner check confirmed that the ledger, relations, marker and original rows remained intact. The subsequent upgrade succeeded. Repeating it preserved the ledger, relation identities and row contents.

### Existing suite with migration 0003

| Suite | Test | Result |
| --- | --- | --- |
| Unit | `test_counter_delta_and_hour_split` | PASS |
| Unit | `test_counter_reset_is_estimated` | PASS |
| Unit | `test_power_only_and_gap_flags` | PASS |
| Unit | `test_simulator_matches_workbook_hourly_energy` | PASS |
| Unit | `test_resolver_scopes_and_versions` | PASS |
| Unit | `test_redfish_parsing` | PASS |
| Unit | `test_prometheus_parsing` | PASS |
| Unit | `test_modbus_against_simulator` | PASS |
| Unit | `test_snmp_ber_roundtrip_with_simulator` | PASS |
| Integration | `test_allocation_equals_rack_meter` | PASS |
| Integration | `test_costs_equal_workbook` | PASS |
| Integration | `test_invoice_equals_workbook_and_is_immutable` | PASS |
| Integration | `test_workbook_roundtrip` | PASS |
| Integration | `test_tenant_isolation_and_roles` | PASS |
| Integration | `test_characteristics_are_validated` | PASS |
| Integration | `test_audit_chain_and_append_only` | PASS |
| Integration | `test_demo_collector_cycle` | PASS |

## Verification script fingerprints

SHA-256 of the distributed Windows scripts. These identify the local harness versions. The scripts require the pre-commit working tree described above.

| Script | SHA-256 |
| --- | --- |
| `FIX-02.3B.4.ps1` | `4932cfe5cb5fac5e4b032eb813c2b4faaa93ecf276b3ca453256564cdaef5841` |
| `FIX-02.3B.5A.ps1` | `c9ee3e44b7e1ccb9b80501d2f7ca430ce325c171e7ddd2a8888338849ece02c0` |
| `FIX-02.3B.5B.ps1` | `35005435e340b65266780fe2d820f5654c382a485db5f771fbf8868572d11610` |
| `FIX-02.3B.5C.ps1` | `960458372ce68b3afda3f786b41b4bddb090a6dadef58fba83f311b8bc935233` |
| `FIX-02.3B.6.ps1` | `ea3a456a2011373ecf6e9af51e46a41ac7bbce3d41691bab8e6ee95419d6b1fe` |

## Remaining work

- FIX-02.3C must resolve trusted input membership, policy coverage and conflicting revisions before publishing billable contributions. Storing two claims for one identity does not ensure the invoice counts it once.
- A required evidence reference was tested for presence. Its authenticity, completeness and correspondence to usage remain application and integration obligations.
- CTM role tests changed transaction context under one PostgreSQL login. Independent login grants, concurrent policy writers, lock contention and production-scale index creation remain unverified.
- Repeat the matrix controls for ambiguous legacy drafts, cross-tenant allocation, rate publication and finalization after consumer integration. Preserve all prior evidence. No deployment or finding closure follows from this report.
