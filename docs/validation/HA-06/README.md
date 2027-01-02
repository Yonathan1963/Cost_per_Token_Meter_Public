# HA-06 — Operator and database availability

[Overview](../README.md) · [Matrix](../TEST-MATRIX.md) · [Environment](../test-environment/TEST-ENVIRONMENT.md) · [HA-05](../HA-05/README.md) · [Finding F-08](../findings/FINDINGS.md#f-08)

**Six matrix objectives passed and one failed.** The combined worker failure preserved every acknowledged write. The earlier operator startup failure remains recorded. A subsequent recovery demonstrated a mitigation in this lab.

[Results](results-summary.txt) · [Troubleshooting](DEBUGGING.md) · [Original script index](SCRIPTS.md) · [Checksums](SHA256SUMS)

> Archive only. Do not execute the scripts during review. Some evict pods, change Helm deployments, write data or abruptly stop Docker workers. Files depend on historical IDs, local paths, prior session state and lab-specific recovery steps. Never run the collection sequentially.

## Scope and evidence

Historical reconstruction for 16–17 December 2026 from the Cost per Token Meter handbook v0.1.1, chapters 69–89, and subsequent PowerShell observations. The application revision was unrecorded. The lab used Kubernetes 1.36.1, CloudNativePG 1.31.0, Helm chart 0.30.0 and PostgreSQL 16.16. Three workers shared one Windows host. Raw logs, backups and generated Helm bundles are excluded.

## HA-06.1–06.4 — Operator replacement

With one operator, the replacement took the lease before reporting Ready. The client received 600 acknowledgements. Helm revision 2 placed three operator pods across three workers. During the next eviction an existing operator on worker 3 acquired leadership 5.54 seconds before the replacement pod became ready. All 600 writes were acknowledged. Operator leadership and the PostgreSQL primary are separate roles.

## HA-06.5 — Worker recovery and failed startup

With worker 3 down, the operator on worker 1 took the lease. The primary remained ctm-pg-2 and the client received 1,200 acknowledgements. The returning manager restarted twice. Raising the startup probe threshold in revision 3 did not meet the restart target on worker 1 either. The HA-06.5t startup objective remains **FAIL**. See the [diagnostic sequence](DEBUGGING.md).

## HA-06.6 — Recovery with the TLS check

Revision 4 added an init container that checked API TLS connectivity before manager startup. The stopped worker hosted the operator leader and standby ctm-pg-1. The lease moved to worker 3. On restart the first TLS attempt timed out and the second succeeded. The manager became ready. An early sample showed three ready instances but only one streaming standby. At the later check the manager had run for 133 seconds, ctm-pg-2 was still primary and both quorum streams showed zero replay gap. This is a lab mitigation with follow-up still open.

## HA-06.7 — Combined loss of both leaders

1. **Backup and restore (d–f).** Export globals without role passwords and logical archives of ctm and postgres. Verify hashes and restore in isolation. After the bootstrap adjustment, four expected login roles were found. Counts matched for 12 of 12 application tables with 5,933 rows. Row contents and point-in-time recovery were outside this check.
2. **Placement (g).** Switch from ctm-pg-2 to ctm-pg-3 on desktop-worker3, already hosting operator leader h5zrp. The write endpoint followed the new primary. All three instances became ready with two quorum streams.
3. **Baseline (h).** The TLS client with synchronous_commit on received 300 acknowledgements and verified all IDs on all instances. The 299 gaps had P50/P95/P99 of 130/130/140 ms and a maximum of 160 ms.
4. **Failure and reconciliation (i–j).** Worker 3 became NotReady and later returned. The new primary was ctm-pg-1 and the observed operator leader was 6kt49. All three instances matched every acknowledged ID and source IP. Both replicas showed zero replay gap at the final sample.

| Client observation | Result |
|---|---:|
| Attempts | 1,200 |
| ACK on old / new primary | 51 / 1,124 |
| Confirmed IDs missing | 0 |
| UNKNOWN IDs absent on all instances | 25 |
| Gap from ACK 51 to ACK 77 | 58.19 s |

The client recorded completion times 51478.41 and 51536.60 seconds. Their difference includes client pacing, connection attempts and timeouts. IDs 52–76 lacked confirmation and were absent on reconciliation. Recovering those operations would require an independent source and duplicate-safe retry handling. The test establishes neither uninterrupted writes nor a general zero-loss guarantee.

## Offline verification

Use sha256sum -c SHA256SUMS in this directory where available. The manifest covers every file except itself. The scripts are historical evidence. Verification requires no cluster access.
