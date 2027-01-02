# Check of the whole application in a cluster

[Findings](../../validation/findings/FINDINGS.md) · [Test installation](../../../deploy/lab/README.md) · [Test matrix](../../validation/TEST-MATRIX.md)

On 28 December 2026 the owner installed the whole application in the Docker Desktop cluster and ran the check program.
All 12 checks passed, and so did the checks of the worker and collector accounts. F-02 to F-07, F-09 and F-10 are therefore VERIFIED.

## Setup

| Item | Value |
| --- | --- |
| Application | Commit `ebf9c2b`, image `ctm-lab:lab` (`b77c1dd17617b`), Helm release `ctmtest`, revision 2 |
| Cluster | Kubernetes 1.36.1, one control plane and three workers on one computer, operator chart 0.30.0 |
| Database | Its own CloudNativePG cluster, PostgreSQL 16.16, three instances with synchronous replication |
| Services | 3 API, 2 worker, 2 collector, 2 pooler and 1 simulator pod, one database account per service |
| Way of the API | Service, then PgBouncer in transaction mode |

## Result

```text
API ready: {"status":"ok","schema":14,"version":"0.1.1"}
PASS  APP   Collectors and worker     5 of 5 meter adapters deliver, the worker computes
PASS  APP   Tenants are separated     another tenant does not see the invoice
PASS  F-01  New source                held until an operator confirms it, then USD 0.10
PASS  F-01  Two feeds, same work      same 100 tokens twice: held, then USD 0.10 (not 0.20)
PASS  F-02  Lines of a final invoice  3 forbidden statements refused
PASS  F-03  Wrong total               1 forbidden statements refused
PASS  F-04  Outdated draft            old draft refused after a price change, new draft USD 0.20 final
PASS  F-05  Parallel work             6 finalizations, 40 deliveries and 6 allocations at once, 0 repeated
PASS  F-06  Trace of a final invoice  evidence keeps 100 tokens, live data shows 150
PASS  F-07  Evidence                  3 forbidden statements refused, audit log valid (418 entries)
PASS  F-09  Overlapping periods       second invoice refused, correction charges only USD 0.05 more
PASS  F-10  Database account          account ctm_api: 9 forbidden statements refused
RESULT: 12 of 12 passed

PASS  F-10  Database account          account ctm_worker: 9 forbidden statements refused
PASS  F-10  Database account          account ctm_collector: 9 forbidden statements refused
```

All 13 pods were ready without a restart.

## Found by this test

The first installation (commit `2e36a8a`) did not work: the API never became ready. CloudNativePG lets only the owner
connect to the database, so all three service accounts were refused. `ctm migrate` now grants `CONNECT`
(commit `9c879d6`), and a test repeats the situation. The upgrade repaired the installation without a loss of data.

## Limits

- The check covers the main case of each finding. The full lists of cases run in CI against PostgreSQL 16, see the report of each finding.
- F-05 ran for seconds and with small data. Long load and the behavior after exhausted retries were not measured.
- No pod, node or database instance failed during the check. The [HA tests](../../validation/README.md) covered the database only.
- The upgrade of an installation that used one shared account, in two steps, was checked against the Kubernetes API but not with real pods.
- All nodes share one computer, and all data is synthetic.
