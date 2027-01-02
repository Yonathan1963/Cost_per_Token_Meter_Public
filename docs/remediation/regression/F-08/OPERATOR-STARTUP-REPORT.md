# F-08: operator startup after a node failure

28 December 2026 · [Finding](../../../validation/findings/FINDINGS.md#f-08) · Files `deploy/cnpg-operator/` · Tests `tests/test_operator_startup.py`

When a node returns, the CloudNativePG operator now waits until the Kubernetes API answers. The waiting has no time limit. The test in the Docker Desktop cluster of the owner has passed.

## What went wrong

At startup the operator asks the API which resources exist. If there is no answer within 10 seconds, it exits. This happens when a node returns and its network is not ready yet. Kubernetes restarts the operator, but the pauses between restarts grow up to five minutes. A longer startup probe does not help, because the process has already ended.

The databases keep running during this time, and another operator can take over. The default of the chart is one operator, so there this protection is missing.

## What changes

| File | Content |
| --- | --- |
| `values.yaml` | Three operators, one per node, replaced one after the other, a disruption budget and 60 seconds for the startup probe |
| `wait-for-api.yaml` | Init container that asks `/readyz` every 2 seconds and starts the operator after the first answer |

The lab used a similar check in Helm revision 4. The new one differs in four points:

- It waits without a limit. The lab check gave up after 60 seconds.
- It waits until the API is ready, not only until TLS works.
- It is a plain patch for `kubectl`. The lab needed a Helm plugin.
- It accepts CA certificates without optional extensions, which newer Python versions refuse.

A wrong certificate ends the init container with a clear message, because waiting does not help there. The container runs without root rights and does not get the token of the service account.

## Tests with the real operator

Kubernetes API server 1.36.1, etcd 3.6.5, operator 1.31.0 built from its source, chart 0.30.0. A proxy interrupted the connection to the API. There were no nodes, so the init container and the operator were started by hand, one after the other.

| Case | Result |
| --- | --- |
| Operator alone, API does not answer | Exit code 1 after 10.1 seconds, `TLS handshake timeout` |
| Operator alone, API closes connections | Exit code 1 after 10.1 seconds, `EOF` |
| With the wait, 45 seconds without an answer | Wait ends after 47 seconds, operator ready about 1 second later |
| With the wait, 45 seconds of closed connections | Wait ends after 46 seconds, operator ready about 1 second later |
| Patch on the installed chart, then `helm upgrade` with a changed value | Init container stays, with Helm 3.19 and Helm 4.3 |

11 automated tests run the script from the patch file against a small TLS server: timeouts, closed connections, an API that is not ready, 40 failed attempts and a wrong certificate.

## First try in the lab of the owner

On 28 December 2026 the update from the lab revision 4 stopped: the fourth operator stayed `Pending`. The old operators allow only one operator per node, all three workers had one, and the default update starts a new pod before it removes an old one. Nothing failed, the old operators kept running.

The case was repeated with API server, scheduler and controllers 1.36.1 and four simulated nodes, with the same result. Now `values.yaml` replaces one operator after the other and spreads only the new version, strictly. In the simulation the stuck update then finished with one operator per worker, a direct update from revision 4 too, and after a node failure the replacement started on another worker. Without the strict rule all three landed on one worker.

## Test in the cluster of the owner

28 December 2026, commit `5f96331`, Docker Desktop with Kubernetes 1.36.1, one control plane and three workers, Helm revision 6. The update finished with one operator per worker. The owner then stopped two workers one after the other, each for about a minute, and checked again two minutes after the start.

| Worker | Messages of the init container | Operator | Database |
| --- | --- | --- | --- |
| `desktop-worker3` | Attempt 1 `TimeoutError`, attempt 2 ready | Running, 1 restart | 3 of 3 ready, primary unchanged |
| `desktop-worker2` | Attempt 1 `TimeoutError`, attempt 2 ready | Running, 1 restart | 3 of 3 ready, primary unchanged |

The one restart is the restart of the node. The timeout in the first attempt is the situation in which the operator failed in HA-06.5t.

The third worker, with the primary, was not stopped. Writes during the failure were not counted, and longer API interruptions were tested only without nodes.

## Limits

1. Kubernetes runs an init container only when it creates the pod or when the node restarts. If only the API fails, a running operator loses its leadership and exits, and Kubernetes restarts it with growing pauses as before. This patch does not change that. The databases keep running, but a failover has to wait for an operator.
2. If the API fails in the short time between the check and the start of the operator, the operator still exits. Kubernetes then restarts it.
3. If the API stays away for a long time, `helm upgrade --wait` and `kubectl rollout status` report a timeout. The pods keep waiting.
4. A cluster with the lab revision 4 has the old init container `ctm-api-tls`. A `helm upgrade` without the plugin of the lab removes it, which was tested with Helm 4.3. Apply the patch after that.
