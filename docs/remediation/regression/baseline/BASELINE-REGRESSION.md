# Local regression baseline

18 December 2026 | FIX-01.2I | Cost per Token Meter 0.1.1

**All 17 existing tests passed before remediation.** The two local runs establish a reference for later changes. All eight findings remain open.

| Run | Suite | Passed | Failed | Skipped | Elapsed |
| --- | --- | ---: | ---: | ---: | --- |
| FIX-01.2G | Unit | 9 | 0 | 0 | 1.16 s |
| FIX-01.2H | Integration | 8 | 0 | 0 | Unrecorded |
| **Total** | **Local baseline** | **17** | **0** | **0** | |

## Revision and evidence

| Reference | Identifier |
| --- | --- |
| Tested main revision, including the remediation plan | `0de7eb968c64593a4bc715146dcd93e97253ffd1` |
| Validation tag | `baseline/ha-validation-2026-12-18` |
| Tagged commit | `62fef565b084784ac9b54e4a68c275a7e68f9350` |
| Original laboratory commit | `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e` |

The tested revision adds only the [remediation plan](../../REMEDIATION-PLAN.md) to the tagged commit. Both local runs ended with a clean working tree. This report summarizes the Windows console outputs for FIX-01.2B through FIX-01.2H. The separate GitHub CI run 50397497954 of the development repository passed its image, Helm and test jobs. The local totals exclude CI.

## Execution environment

| Component | Observed configuration |
| --- | --- |
| Host | Windows 11 Pro, Windows PowerShell 5.1, 64-bit Python 3.12.10 |
| Isolated environment | `%LOCALAPPDATA%\CTM-Regression\venv`, pip 25.0.1 |
| Test tools | pytest 9.2.0, Ruff 0.17.8, AnyIO 4.16.0 reported in the unit run |
| PostgreSQL client | psycopg 3.3.10, psycopg-binary 3.3.10, psycopg-pool 3.3.4 |
| Application libraries | FastAPI 0.168.3, HTTPX 0.29.0, openpyxl 3.1.5, python-multipart 0.0.37, Uvicorn 0.58.0 |
| Database | PostgreSQL 16.16, local image `postgres:16-alpine`, short image ID `38fc304aa5b1` |
| Docker Desktop | `desktop-linux`, container `ctm-regression-pg`, network `ctm-regression-net`, volume `ctm-regression-pgdata` |

The virtual environment passed dependency and import checks. The version list is partial. The import of prometheus_client succeeded, but the console output omitted its version. Both runs loaded the checkout's src directory explicitly with Python isolated mode and bytecode generation disabled. The pytest cache provider was disabled. The integration runner also disabled third-party plugin autoloading.

## Database isolation and cleanup

- The dedicated instance published port 5432 on `127.0.0.1:55432`. The integration runner compared the server start time observed inside the container with the value returned over the host connection.
- The read-only preflight confirmed database `ctm_regression`, role `ctm_regression_runner`, row security enabled and database CREATE permission for schema creation. The role had no superuser, database creation, role creation, replication or RLS bypass privileges. Windows stored credentials in encrypted form outside the checkout.
- Before setup, public was the only user schema and contained zero tables. The [session fixture](../../../../tests/conftest.py) created `ctm_test_db57d80b`, selected it through search_path, ran the application migration runner and seeded the catalog.
- The runner verified the recorded versions and SHA-256 checksums in schema_migrations against the UTF-8 SQL text of [0001](../../../../db/migrations/0001_schema_v1_3.sql) and [0002](../../../../db/migrations/0002_application.sql). The archived 0003 preview was excluded.
- The approved fixture teardown dropped the temporary schema. The independent postcheck found only public among user schemas and zero public tables. The integration process returned exit code 0. The dedicated container and volume were retained.

## Test results

### FIX-01.2G — [Unit tests](../../../../tests/test_units.py)

| Test | Result |
| --- | --- |
| `test_counter_delta_and_hour_split` | PASS |
| `test_counter_reset_is_estimated` | PASS |
| `test_power_only_and_gap_flags` | PASS |
| `test_simulator_matches_workbook_hourly_energy` | PASS |
| `test_resolver_scopes_and_versions` | PASS |
| `test_redfish_parsing` | PASS |
| `test_prometheus_parsing` | PASS |
| `test_modbus_against_simulator` | PASS |
| `test_snmp_ber_roundtrip_with_simulator` | PASS |

### FIX-01.2H — [Integration tests](../../../../tests/test_integration.py)

| Test | Result |
| --- | --- |
| `test_allocation_equals_rack_meter` | PASS |
| `test_costs_equal_workbook` | PASS |
| `test_invoice_equals_workbook_and_is_immutable` | PASS |
| `test_workbook_roundtrip` | PASS |
| `test_tenant_isolation_and_roles` | PASS |
| `test_characteristics_are_validated` | PASS |
| `test_audit_chain_and_append_only` | PASS |
| `test_demo_collector_cycle` | PASS |

## Interpretation and follow-up

The [historical matrix](../../../validation/TEST-MATRIX.md) retains 22 PASS, 8 FAIL and 1 PARTIAL across 31 objectives. Those experiments include laboratory controls. Their outcomes remain separate from this baseline.

| Open findings | Evidence still needed |
| --- | --- |
| F-01 | Compare full overlap, partial overlap, replay and independent usage against known unique events. Workbook agreement alone cannot establish usage identity. |
| F-02, F-03 | The invoice test rejects a header update after finalization. Exercise line insertion and reassignment, invalid totals and concurrent edits. |
| F-04, F-05 | Change billing inputs between draft and finalization. Exercise competing writers, lock ordering, bounded retries and exhaustion. |
| F-06, F-07 | The existing trace check reads the draft before finalization. Verify frozen evidence after source changes and reject invalid snapshots. |
| F-08 | Repeat operator recovery in an approved HA environment. The local simulator test does not exercise operator recovery. |

Keep this baseline unchanged. Record subsequent runs separately by finding, revision and run ID. Apply the closure criteria in the [findings register](../../../validation/findings/FINDINGS.md).
