# Operations: High Availability and Software Lifecycle

[Deutsch](../de/operations.md) · [README](../../README.md)

If the numbers of this application become the basis of invoices, it has to run like a
billing system: no lost readings, no double counting, updates without downtime, and every
change traceable. This document describes how to install, update, back up and run it on
Kubernetes. The design is explained in [architecture.md](architecture.md), sections 6 and 7.

> The Helm chart ran with separate database accounts in a Docker Desktop cluster with three workers
> ([report](../remediation/regression/CLUSTER-CHECK-REPORT.md)). It has not yet run on a production
> cluster. Test it on a staging cluster first, for example with [deploy/lab](../../deploy/lab/README.md).

## 1. Target picture

| Component | Replicas | Spread | Disruption budget |
|---|---|---|---|
| API and web UI | 3 (HPA 3 to 10 optional) | zones and nodes | at least 2 available |
| Worker | 2 (one leader) | zones and nodes | at most 1 unavailable |
| Collector | 2 or more | zones and nodes | at most 1 unavailable |
| PostgreSQL (CloudNativePG) | 3 instances, synchronous `ANY 1` | anti-affinity per node | managed by the operator |
| PgBouncer pooler | 2 | | |

## 2. Build and publish the image

The CI workflow in `.github/workflows/release.yml` builds and pushes the image to the GitHub
Container Registry when you push a tag `v*`, and attaches the packaged Helm chart to the
GitHub release. Manually:

```bash
docker build -t ghcr.io/<owner>/cost-per-token-meter:0.2.0 .
docker push ghcr.io/<owner>/cost-per-token-meter:0.2.0
```

Make the package public in GitHub (Packages, Package settings) or configure
`imagePullSecrets` in the chart.

## 3. Install

### 3.1 CloudNativePG operator (once per cluster)

```bash
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm upgrade --install cnpg cnpg/cloudnative-pg --namespace cnpg-system --create-namespace \
  --version 0.30.0 -f deploy/cnpg-operator/values.yaml
kubectl -n cnpg-system patch deployment cnpg-cloudnative-pg \
  --patch-file deploy/cnpg-operator/wait-for-api.yaml
kubectl -n cnpg-system rollout status deployment cnpg-cloudnative-pg
```

The values run three operators on different nodes, so another one takes over if a node fails.
The patch adds an init container that waits until the Kubernetes API answers. Without it, the
operator exits if a returning node has no network yet, and Kubernetes restarts it with growing
pauses. Run the patch again after you uninstall and install the operator; `helm upgrade` keeps it.

- A pod in the status `Init:0/1` waits for the API. The reason is in
  `kubectl -n cnpg-system logs <pod> -c wait-for-api`.
- The init container uses the public image `python:3.12-slim`. Change the image in the file if
  your cluster pulls from an internal registry.

Use an operator version that supports the `synchronous` stanza with `dataDurability`
(1.26 or newer). Check the [CloudNativePG documentation](https://cloudnative-pg.io/documentation/)
for the current release.

### 3.2 The application

```bash
kubectl create namespace metering
kubectl -n metering create secret generic ctm-bootstrap --from-literal=token="$(openssl rand -hex 24)"

helm upgrade --install ctm deploy/helm/cost-per-token-meter -n metering \
  --set image.repository=ghcr.io/<owner>/cost-per-token-meter \
  --set image.tag=0.2.0 \
  --set bootstrap.existingSecret=ctm-bootstrap \
  --set api.ingress.enabled=true \
  --set api.ingress.className=nginx \
  --set api.ingress.host=metering.example.com \
  --set "api.ingress.tls[0].secretName=metering-tls" \
  --set "api.ingress.tls[0].hosts[0]=metering.example.com"
```

What happens:

1. Helm creates the PostgreSQL cluster (`ctm-pg`, database `ctm`, owner `ctm`, not a
   superuser), the PgBouncer pooler, the Deployments, Services, PodDisruptionBudgets and
   NetworkPolicies.
2. The migration job (`post-install` hook) waits for the database, applies the schema and adds
   the default parameters and characteristics. It creates no accounts.
3. The API pods become ready as soon as the schema is there. If no active operator exists,
   they create one from the bootstrap token within a few seconds.

Sign in with the bootstrap token and create personal accounts; then you no longer need the
bootstrap token for daily work:

```bash
kubectl -n metering exec deploy/ctm-api -- ctm create-principal alice operator
kubectl -n metering exec deploy/ctm-api -- ctm create-principal gateway-prod ingest
kubectl -n metering exec deploy/ctm-api -- ctm create-principal acme-viewer tenant_viewer --tenant acme
```

Each command prints the new token once.

### 3.3 External PostgreSQL instead of CloudNativePG

```bash
kubectl -n metering create secret generic ctm-db --from-literal=url='postgresql://ctm:...@pg.example:5432/ctm?sslmode=require'
helm upgrade --install ctm deploy/helm/cost-per-token-meter -n metering \
  --set database.mode=external --set database.external.existingSecret=ctm-db ...
```

The role in the URL must own the database but must not be a superuser (row-level security).
If the API should go through a transaction-mode pooler, give its URL in
`database.external.poolerSecret`; collectors, worker and migrations always use the direct URL
because they need session advisory locks.

### 3.4 Demo on Kubernetes

`--set demo.enabled=true` loads the sample rack, starts the device simulator, and creates the
public demo accounts. Only for test clusters.

### 3.5 One database account per service

The account `ctm` owns the tables, and an owner can switch off the rules that protect final
invoices and the audit log. With `database.separateAccounts=true` only the migration job (and the
demo seed) uses it. The other pods use:

| Account | Used by | Cannot |
| --- | --- | --- |
| `ctm_api` | API | change tables or rules, edit the audit log or frozen evidence, write the billing basis, read token hashes |
| `ctm_worker` | worker | the same, and write invoices, prices or sources, read token hashes or audit entries |
| `ctm_collector` | collectors | the same, and read usage, invoices or accounts |

`ctm migrate` sets the rights of these accounts on every run and removes any others.

The API and the worker rebuild the billing basis through database functions (migration `0014`),
which check every window against the stored evidence. Decisions of an operator, such as confirming
a source or creating an account, also need the token of an active operator there.

If separate accounts were already on before migration `0014`, the old API pods answer with an error
from the migration until they are replaced, usually for about a minute. Gateways must repeat their calls.

**New installation:** add `--set database.separateAccounts=true` to the command in 3.2.

**Existing installation with CloudNativePG:** upgrade twice.

```bash
# 1. creates the accounts and their secrets; nothing else changes
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set image.tag=<new>
kubectl -n metering get cluster ctm-pg -o jsonpath='{.status.managedRolesStatus.byStatus.reconciled}'
#    wait until it lists ctm_api, ctm_worker and ctm_collector

# 2. switches the services over
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set database.separateAccounts=true
```

If you start with step 2, the migration job stops with *database accounts are missing* and the
running pods stay as they are.

**External PostgreSQL:** an administrator creates the three accounts once. Then store their URLs in
secrets with the key `url` and name them in `database.external.apiSecret`, `workerSecret` and
`collectorSecret`. `apiSecret` may point to the pooler.

```sql
CREATE ROLE ctm_api       LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE ctm_worker    LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE ctm_collector LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
```

If several installations share one PostgreSQL server, give each its own names with
`CTM_DB_ACCOUNT_PREFIX` (`extraEnv`; external database only).

**Check:** `GET /api/v1/audit/verify` returns `"database_account": null`. Otherwise it names the
problem, and each service writes it to its log at the start.

**Back:** `--set database.separateAccounts=false` returns to one account. No data changes.

**Docker Compose** does all this by itself, also for an existing database. If you changed
`POSTGRES_PASSWORD` after the database was created, set it back to the original value first.

## 4. Updates without downtime

### 4.1 Procedure

```bash
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set image.tag=0.2.0
kubectl -n metering rollout status deploy/ctm-api
```

1. **Migration first.** The `pre-upgrade` hook runs `ctm migrate` with the *new* image. If it
   fails, Helm stops and nothing else changes.
2. **Rolling update.** Each Deployment replaces one pod at a time (`maxSurge: 1`,
   `maxUnavailable: 0`). A new API pod gets traffic only when `/healthz/ready` is green.
   An old pod waits 10 seconds in `preStop`, so the load balancer stops sending requests,
   then finishes its open requests.
3. **Worker and collectors** release their advisory locks on `SIGTERM`. The other replica
   takes the leader role or the adapter leases within one cycle. Readings are not lost: the
   new owner continues from the counter stored in the database, and the hour is recomputed.

### 4.2 Rules for every release (expand and contract)

| Allowed in release N | Not allowed in release N |
|---|---|
| new table, new view | drop or rename a table, column or view that release N−1 uses |
| new nullable column or column with default | make an existing column `NOT NULL` without default |
| new index (`CREATE INDEX CONCURRENTLY` in its own migration) | change the meaning of an existing column |
| new parameter key with default | remove a parameter key that old code reads |

To remove something: stop using it in release N, remove it in release N+1. Raise
`SCHEMA_VERSION_REQUIRED` in `src/ctm/__init__.py` only when the code really needs the new
schema. Never edit a migration that was already applied; add a new file.

### 4.3 Rollback

```bash
helm history ctm -n metering
helm rollback ctm <revision> -n metering
```

The schema stays at the newer version, which the old code tolerates because of the rules
above. Results are recomputable: after a rollback, recompute the affected hours with
`ctm allocate --start ... --end ...`.

### 4.4 PostgreSQL updates

- **Minor versions and operator updates**: CloudNativePG updates the replicas first, then
  switches the primary over (`primaryUpdateMethod: switchover`). Clients reconnect within
  seconds. The API's readiness check and the collectors' retry cover the short gap.
- **Major versions** (for example 16 to 17): plan them. CloudNativePG supports an in-place
  major upgrade (with downtime) and the import of a running cluster into a new cluster. Test
  on a copy, see the CloudNativePG documentation.

### 4.5 Kubernetes maintenance

`kubectl drain` respects the PodDisruptionBudgets: at least two API pods stay up, and at most
one worker and one collector are moved at a time.

### 4.6 Update a Docker Compose installation

Run these commands in the folder of the repository. The data stays in the volume `pgdata`.

```bash
docker compose exec -T db pg_dump -U postgres -Fc ctm > ../ctm-backup.dump   # 1. backup
git pull                                                                    # 2. new version
docker compose up -d --build                                                # 3. update and restart
curl http://127.0.0.1:8080/healthz/ready                                    # 4. status, schema and version
```

In Windows PowerShell, `>` damages a binary file. Use this command for step 1:

```powershell
cmd /c "docker compose exec -T db pg_dump -U postgres -Fc ctm > ..\ctm-backup.dump"
```

The services `accounts`, `migrate` and `seed` end with *Exited*; that is correct. After an update from a
version before migration `0011`, create drafts again. Older final invoices stay valid, but have no frozen
evidence. The update from 0.1.0 was [tested](../remediation/regression/UPGRADE-CHECK-REPORT.md).

## 5. Backup and recovery

| What | How | Note |
|---|---|---|
| Database | `database.cnpg.scheduledBackup.enabled=true`: daily volume snapshots, or the Barman Cloud plugin to object storage with continuous WAL archiving | WAL archiving enables point-in-time recovery |
| Configuration | the Helm values in Git; Secrets in your secret manager | |
| Workbook exports, CSV invoices | in the ERP and your document archive | |

Recovery is a new CloudNativePG cluster bootstrapped from a backup (optionally to a point in
time), then `helm upgrade --set ...` pointing to it, or `database.mode=external`. Test a
restore at least once per quarter: a backup that was never restored is not a backup.

Disaster recovery across regions: a CloudNativePG *replica cluster* in the second region,
continuously fed from the object store; on failover promote it and point the application to
it.

## 6. Monitoring and alerts

| Signal | Source | Alert when |
|---|---|---|
| API availability, latency | `/metrics` `ctm_api_request_seconds`, ingress metrics | error rate or p95 latency high |
| Readiness | `/healthz/ready` | not ready for more than 2 minutes |
| Adapter errors | `:9100/metrics` `ctm_collector_errors_total`, page *Meters & adapters* | errors for more than 3 intervals |
| Readings | `ctm_collector_samples_total` | no samples of an adapter for 5 minutes |
| Worker leader | `ctm_worker_is_leader` (sum over pods) | sum is not 1 for 5 minutes |
| Worker jobs | `ctm_worker_runs_total{status="failed"}`, table `job_run` | any failed run |
| Data quality | table `alert`, dashboard | meter gap jump, coverage below 99.5 %, PUE implausible |
| Billing | table `alert`: `usage_hold`, `late_usage`, `stale_rate_card` | any new alert: an operator or finance has to decide |
| Audit chain | `GET /api/v1/audit/verify` (daily cron) | `valid: false`, or `invoice_evidence.damaged` is not empty |
| Database | CloudNativePG PodMonitor (`database.cnpg.monitoring=true`) | replication lag, failover, disk usage |

Enable `serviceMonitor.enabled=true` if the Prometheus operator runs in the cluster; it adds
a ServiceMonitor for the API and a PodMonitor for workers and collectors.

## 7. Security checklist

- [ ] Personal accounts created; bootstrap token stored in a secret manager and rotated.
- [ ] Demo mode off (`demo.enabled=false`), no demo tokens in the database.
- [ ] TLS on the ingress; access limited to the company network or behind SSO.
- [ ] Database role is not a superuser (`/healthz/ready` shows no warning).
- [ ] One database account per service (section 3.5); `database_account` is `null` in `/api/v1/audit/verify`.
- [ ] Collectors reach only the out-of-band network (`networkPolicy.collectorEgressCIDRs`).
- [ ] Read-only accounts on BMCs, PDUs and meters; credentials only in Kubernetes Secrets.
- [ ] Redfish with TLS verification (`verify_tls` true or a CA bundle), SNMPv3 where possible.
- [ ] Gateway sends token counts only, never prompts or responses.
- [ ] Audit chain verified daily; database backups encrypted.
- [ ] Clocks synchronized (NTP/PTP) on hosts and meters.

## 8. Data volume and retention

The demo rack with 44 meters read every 10 to 60 seconds wrote about 110,000 readings a day
in the local test, about 20 MB a day or 0.6 GB a month including indexes. The gateway usage is
aggregated per minute and key, which keeps it small. Version 0.2.0 has no automatic retention
or partitioning yet; keep raw readings for at least 13 months (NFR-07) and delete older ones
with a scheduled SQL job after the invoices of that period are final. For many racks, plan
partitioning of `meter_reading` by day or TimescaleDB (see the comment in the schema).

## 9. Release process

1. Work on a branch, open a pull request. CI runs lint, tests against PostgreSQL, the image
   build and `helm lint`.
2. Update `CHANGELOG.md`, the version in `pyproject.toml`, `src/ctm/__init__.py` and
   `Chart.yaml` (`version` and `appVersion`).
3. Merge, tag `vX.Y.Z`, push the tag. The release workflow publishes the image and the chart.
4. Upgrade staging, run the checks of the user guide (dashboard, invoice of a test tenant,
   audit verify), then production.

Versioning: semantic versioning. A minor release may add schema (expand). A major release may
remove what the previous minor release stopped using (contract).
