# F-01 — Baseline reproduction of overlapping usage charges

**REPRODUCED · 4 billing failures, 2 passing controls · F-01 remains open**

| Reference | Value |
| --- | --- |
| Run | FIX-02.2B / b0a60031d1114db2a4ac7f936fd90ec6 |
| Start | 2026-12-18 22:39:56 UTC |
| Application | Cost per Token Meter 0.1.1 at `3563ab8e44b8a26b06a906cdbf80748ce6fa68d9` |
| Database | PostgreSQL 16.16, dedicated ctm_regression instance, non-superuser runner |
| Cases | [F01-B01 through B03](../F-01-TEST-MATRIX.md) in both input orders |
| Context | [F-01](../../../../validation/findings/FINDINGS.md#f-01) · [ADR-001](../../../decisions/ADR-001-usage-source-ownership.md) |

## Method

The synthetic ledger assigns 50 output tokens to each successful event A through D. The gateway reports AB as one hourly aggregate without member IDs. The request feed identifies individual events. The oracle counts the union of both event sets and applies USD 1,000 per million tokens. GR means gateway first and RG means requests first. Rollup follows both submissions.

Each case ran in a separate schema and transaction. The runner applied the SQL text of migrations 0001 and 0002 directly, seeded the catalog, called the application handlers in system context, ran rollup and allocation, generated a token invoice and finalized it. It read the resulting rows inside that transaction, then rolled back and checked that the schema was gone.

## Observations

| Case | Order | Gateway | Requests | Unique tokens | Billed tokens | Due USD | Billed USD | Excess USD | Verdict |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| F01-B01-A | GR | AB | AB | 100 | 200 | 0.10 | 0.20 | 0.10 | FAIL |
| F01-B01-B | RG | AB | AB | 100 | 200 | 0.10 | 0.20 | 0.10 | FAIL |
| F01-B02-A | GR | AB | BC | 150 | 200 | 0.15 | 0.20 | 0.05 | FAIL |
| F01-B02-B | RG | AB | BC | 150 | 200 | 0.15 | 0.20 | 0.05 | FAIL |
| F01-B03-A | GR | AB | CD | 200 | 200 | 0.20 | 0.20 | 0.00 | PASS |
| F01-B03-B | RG | AB | CD | 200 | 200 | 0.20 | 0.20 | 0.00 | PASS |

All six runs produced one 100-token gateway interval and one 100-token request rollup. Each invoice reached final status with one 200-token output line. The header and line sum agreed at USD 0.20. Both orders reproduced the historical pattern. Full overlap doubled the charge. Partial overlap increased it by one third. Independent work was billed correctly. All six rollback checks passed.

## Interpretation and limits

A consistent invoice sum can include duplicated work. The baseline cannot infer gateway membership from totals. The independent ledger supplies that knowledge for this experiment. Preserve B03 as a control against discarding distinct work. Use E01–E03 for verified identity after remediation and E05 for insufficient evidence in event mode.

The six runs cover three baseline cases. They establish no customer impact, durable commit behavior, HTTP authentication, concurrent writer behavior or energy distribution. Allocation produced zero rows in every case. The results do not verify a correction.

## Evidence and replay

- [Original JSONL](F01-b0a60031d1114db2a4ac7f936fd90ec6.jsonl) contains the run header, migration text digests, six case records and summary.
- [Original PowerShell runner](FIX-02.2B.ps1) requires a clean checkout at the exact tested commit and the isolated Windows test environment. Keep the runner outside that checkout when replaying. Store any new run separately.
- [SHA256SUMS](SHA256SUMS) covers the original runner, original JSONL and this report. The local Git attributes preserve file bytes across platforms.
