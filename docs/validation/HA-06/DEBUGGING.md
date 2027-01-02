# HA-06 troubleshooting record

[Report](README.md) · [Script index](SCRIPTS.md) · [F-08](../findings/FINDINGS.md#f-08)

| Stage | Observation | Diagnostic decision and outcome |
|---|---|---|
| 5, worker 3 | Manager port 9443 refused connections. Six failed startup probes over 25 seconds preceded a Kubernetes Killing event. | The event explained a restart. It did not explain why the manager was unavailable. |
| 5c | Helm history returned success but the revision check stopped before the dry run. | The PowerShell 5.1 correction verified revision 2 before and after the preview. The initial abort made no cluster change. |
| 5d–f | Revision 3 raised the threshold from six to twelve failures at five-second intervals. Worker 1 still showed two manager restarts. | The write test passed. The target of at most one restart failed. |
| 5r–t | Current logs showed a successful start. Previous manager logs showed a TCP timeout to 10.96.0.1 port 443 during API discovery and exit code 1. | A longer probe window cannot keep an already exited process alive. Later API readiness and kindnet connectivity did not establish the failing pod's network path at the time. |
| 5u–z, 6 | Revision 4 introduced the TLS init check. | During recovery the second attempt succeeded after one timeout. Confirmed manager readiness and both streams separately. Repeat across workers and longer interruptions before broader adoption. |
| 7b–b1 | The first plugin help check aborted. | The repeat captured exit 0, 41 lines and one matching usage line. No promotion was requested in this check. |
| 7e–e1 | Restoring globals failed on the pg_monitor grant as postgres. | The isolated retry used postgres as bootstrap role. Only CREATE ROLE postgres was skipped in a verified temporary SQL copy. Membership and grantor were checked. The original archive remained intact. |

A retry after a diagnostic failure must account for prior side effects. For a worker interruption, inspect Docker state, node readiness, both leases, the write endpoint and replication before any further action. Preserve worker volumes and attempt markers.
