# HA-05 — Client writes during PostgreSQL and worker failures

[Overview](../README.md) · [Test matrix](../TEST-MATRIX.md) · [Environment](../test-environment/TEST-ENVIRONMENT.md) · [HA-04](../HA-04/README.md)

**PASS for retention of acknowledged writes.** All 1,429 acknowledged IDs from the two failure runs were present on all three instances. Of 71 attempts without confirmation, one persisted. The other 70 were absent.

This retrospective report uses the Cost per Token Meter handbook v0.1.1, chapters 59–68 (16 December 2026). The application revision was unrecorded. The [summary](results-summary.txt) and five original scripts are covered by [SHA256SUMS](SHA256SUMS). Raw client logs are outside this archive.

> **Archive only. Do not execute during documentation review.** These scripts create lab objects and write data. HA-05.4 abruptly stops PostgreSQL. HA-05.5 kills the Docker container hosting the primary worker. The historical marker backup covered only three schemas. If interrupted, inspect the worker and cluster before recovery and do not repeat the fault injection.

## HA-05.1–05.3 — Establish client behavior

The client used the ctm-pg-rw service in ctm-db-lab on docker-desktop. After HA-04, ctm-pg-2 was primary and both replicas had reached its WAL position on timeline 4. The connection check confirmed TLS and synchronous_commit on.

The two pgbench 16.16 runs targeted 10 transactions per second. Each completed 300 transactions. Latencies include delay relative to the planned start.

| Test and original script | Mean ms | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| [HA-05.2 · Single session](HA-05-Baseline.txt) | 7.544 | 7.003 | 11.891 | 16.828 |
| [HA-05.3a · New connection per transaction](HA-05-Connect.txt) | 21.058 | 18.902 | 33.141 | 43.590 |

[HA-05.3b · Reconnect](HA-05-Reconnect.txt) terminated the test backend after ID 150. A second psql session wrote IDs 151–300 on the same primary. The server-side insert interval across the switch was 131.161 ms, including a planned 100 ms pause. The other 298 intervals averaged 108.587 ms. This single switch occurred between transactions.

## HA-05.4–05.5 — Reconcile client and database records

Both failure runs sent each ID once over a new TLS connection. ACK means the client confirmed success. UNKNOWN means the client could not determine the outcome. Compare IDs per run against all three database instances before interpreting an UNKNOWN.

| Original script | Attempts | ACK | UNKNOWN | UNKNOWN found | Rows per instance | ACK gap |
|---|---:|---:|---:|---:|---:|---:|
| [HA-05.4 · Process stop](HA-05-4-Lasttest.txt) | 500 | 474 | 26 | 1 | 475 | 16.11 s |
| [HA-05.5 · Worker loss](HA-05-5-Worker-Lasttest.txt) | 1,000 | 955 | 45 | 0 | 955 | 81.15 s |

### Process stop — ID 95 persisted without confirmation

The client received 69 confirmations from ctm-pg-2 and 405 from ctm-pg-1. The source IP stored with ID 95 identified the new primary. Its first confirmed ID was 96.

| Seconds since ACK 69 | Client observation |
|---:|---|
| 10.87 | Attempt 95 started |
| 14.88 | Attempt 95 ended without confirmation |
| 14.98 | Attempt 96 started |
| 16.11 | ACK 96 received |

The former primary temporarily entered CrashLoopBackOff before returning to Ready. Its restart count rose from two to four. The test client did not restart.

### Worker loss — writes resumed before restart

The client on desktop-worker3 received ACK 120 from ctm-pg-2 while desktop-worker, which hosted ctm-pg-1, was still stopped. Only then did the script request the worker restart. All three instances returned to Ready. All 45 unconfirmed IDs were absent.

## HA-05.6 — Billing implications and limits

The gap between confirmations was 65.04 seconds longer in the worker run. These gaps include client pauses, connection attempts and timeouts. HA-04 measured from the stop request to observed takeover, so its timing has a different origin.

Replaying ID 95 under a new business identifier could duplicate a charge. A recovery design should retain stable operation IDs, enforce deduplication and reconcile missing operations against an independent durable source. These experiments used a test client. CTM retry behavior, exactly-once billing and a general zero-loss recovery objective remain unverified.

For offline verification, run sha256sum -c SHA256SUMS from this directory where available.
