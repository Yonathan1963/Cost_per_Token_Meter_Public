# Regression reports

[Findings](../../validation/findings/FINDINGS.md) · [Test matrix](../../validation/TEST-MATRIX.md) · [Decisions](../decisions/README.md)

State on 28 December 2026. Each report names the change, the checks and the remaining limits.

| Finding | Status | Report | Automated tests |
| --- | --- | --- | --- |
| F-01 Double counting | CLOSED | [Billing basis](F-01/BILLING-BASIS-REPORT.md) | `test_usage_basis`, `test_usage_acceptance`, `test_usage_sources` |
| F-02, F-03 Lines and totals | VERIFIED | [Invoice integrity](F-02-F-03/INVOICE-INTEGRITY-REPORT.md) | `test_invoice_integrity` |
| F-04 Outdated drafts | VERIFIED | [Draft basis](F-04/DRAFT-BASIS-REPORT.md) | `test_invoice_basis` |
| F-05 Lock order | VERIFIED | [Lock order](F-05/LOCK-ORDER-REPORT.md) | `test_lock_order` |
| F-06, F-07 Evidence | VERIFIED | [Evidence](F-06-F-07/EVIDENCE-REPORT.md) | `test_invoice_evidence` |
| F-08 Operator startup | VERIFIED | [Operator startup](F-08/OPERATOR-STARTUP-REPORT.md) | `test_operator_startup` |
| F-09 Overlapping periods | VERIFIED | [Corrections](F-09/CORRECTIONS-REPORT.md) | `test_invoice_corrections` |
| F-10 Database accounts | VERIFIED | [Accounts](F-10/DATABASE-ACCOUNTS-REPORT.md), [protected operations](F-10/PROTECTED-OPERATIONS-REPORT.md) | `test_service_accounts` |

| Whole application | Report |
| --- | --- |
| Installation in a Kubernetes cluster | [Cluster check](CLUSTER-CHECK-REPORT.md) |
| Update of a Docker Compose installation from 0.1.0 | [Update check](UPGRADE-CHECK-REPORT.md) |

CI runs the whole suite on every pull request against PostgreSQL 16 with separate database accounts:
1345 tests on 28 December 2026. To run it yourself, see *Development* in the [README](../../../README.md#development).

## Earlier work

The other documents in [F-01](F-01) and the [baseline](baseline/BASELINE-REGRESSION.md) record the work of 18 to 25 December 2026:
the reproduction of F-01, the first engine modules and the offline checks of Compose, accounts and first start. They describe the
state of their date. Test cases marked *not run* there were not run later. What was used in the end is in the
[decision index](../decisions/README.md).
