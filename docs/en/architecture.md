# Architecture

[Deutsch](../de/architecture.md) · [README](../../README.md)

This document describes how the Cost per Token Meter is built: the components, the
data flow from the meters M1 to M6 to an invoice line, the data model, the calculation,
tenant isolation, high availability and the software lifecycle. Section numbers in
brackets, such as (FR-06), refer to the requirements catalog (Table 10) of the article
*"What Does a Token Really Cost?"*.

## 1. Overview

```mermaid
flowchart LR
  subgraph DC["Data center (out-of-band network)"]
    M1["M1 facility meter<br/>switchboard / UPS"]
    M2a["M2a rack feed<br/>tap-off meter"]
    M2["M2 rack PDU /<br/>power shelf"]
    M3["M3 BMC<br/>per server"]
    M4["M4 GPU<br/>DCGM exporter"]
    M6["M6 heat meter<br/>CDU / RDHx"]
  end
  GW["M5 AI gateway<br/>tokens per request"]
  subgraph APP["Cost per Token Meter"]
    COL["Collector x2<br/>adapters, leases"]
    API["API + web UI x3<br/>stateless"]
    WRK["Worker x2<br/>leader-elected"]
    DB[("PostgreSQL HA<br/>1 primary + 2 sync replicas")]
  end
  ERP["ERP / finance"]
  USERS["Operators, finance,<br/>auditors, tenants"]
  M1 & M2a & M6 -- Modbus TCP --> COL
  M2 -- SNMP / Redfish --> COL
  M3 -- Redfish --> COL
  M4 -- Prometheus /metrics --> COL
  GW -- "push /api/v1/ingest" --> API
  COL --> DB
  API <--> DB
  WRK <--> DB
  USERS -- HTTPS --> API
  API -- CSV export --> ERP
```

One container image runs in five roles, selected by the command:

| Role | Command | Replicas | State | Purpose |
|---|---|---|---|---|
| API and web UI | `ctm api` | 3 (HPA possible) | none | REST API `/api/v1`, web UI, ingest of tokens, health and metrics |
| Worker | `ctm worker` | 2 (one active) | none | hourly rollup, allocation, costing, data quality, alerts |
| Collector | `ctm collector` | 2 or more | none | reads the meters through adapters, writes interval energy |
| Migration | `ctm migrate` | job | none | applies database migrations before an update |
| Simulator | `ctm simulator` | demo only | none | behaves like real meters (Redfish, DCGM, Modbus, SNMP) and a gateway |

All state is in PostgreSQL. Any pod can be killed at any time.

## 2. Module map

The application follows the ten modules of Figure 10 in the article.

| # | Module (article) | Implementation |
|---|---|---|
| 1 | Adapters | `ctm.adapters` (sim, redfish, dcgm, modbus, snmp, plugin entry points), `ctm.collector`, `POST /api/v1/ingest/usage` and `/ingest/requests` (OpenTelemetry mapping) |
| 2 | Readings and data quality | `meter_reading` with quality flag, `ctm.engine.quality` (meter gap, coverage, PUE plausibility), `alert` |
| 3 | Registry | `site, rack, node, gpu, meter, deployment, app, api_key, tenant`, generic registry API with characteristics |
| 4 | Parameters | `parameter` (versioned, scope global, site or rack), `token_weight`, `power_price`, `cost_pool` (all with `valid_from`, never overwritten) |
| 5 | Allocation engine | `ctm.engine.allocation` (hourly, reproducible), `deployment_energy` |
| 6 | Calibration | not yet implemented (roadmap); token weights are maintained as versioned parameters |
| 7 | Rating | `ctm.engine.costing` (full cost, price per EOT, rate card), `tenant_contract` (token or three-part tariff) |
| 8 | Invoicing and ERP export | `ctm.engine.billing` (draft, finalize, trace), CSV export |
| 9 | Portal, API, dashboards | `ctm.api.main`, web UI in `src/ctm/static`, OpenAPI at `/docs` |
| 10 | Audit, security, tenant isolation | `audit_log` (hash chain), row-level security, roles and tokens in `principal` |

## 3. From the meter to the invoice line

```mermaid
sequenceDiagram
  autonumber
  participant Meter as Meter (M1-M6)
  participant Col as Collector
  participant GW as Gateway (M5)
  participant DB as PostgreSQL
  participant Wrk as Worker (leader)
  participant Fin as Finance
  loop every interval (e.g. 10 s to 60 s)
    Col->>Meter: read counter (kWh) and power (W)
    Col->>DB: meter_counter_state (last counter)
    Col->>DB: meter_reading per interval, split at hour boundaries, quality flag
  end
  GW->>DB: usage_interval (tokens per class, requests, failed) via API
  loop every minute, last N hours again
    Wrk->>DB: rollup request_usage -> usage per hour
    Wrk->>DB: allocation -> deployment_energy (IT and facility kWh, useful EOT)
    Wrk->>DB: quality -> meter gap, coverage, alerts
  end
  Fin->>DB: compute costs, publish rate card
  Fin->>DB: create invoice (draft) -> finalize (immutable)
  Fin->>DB: trace line -> readings and usage, export CSV
```

### 3.1 Counters, not power samples

Adapters prefer the cumulative energy counter of a device (kWh). The collector keeps the
last counter per meter in `meter_counter_state` and writes the difference as interval
energy. Intervals that cross an hour boundary are split proportionally, so every hour
gets exactly its energy. Rules:

| Situation | Result | Quality flag |
|---|---|---|
| Counter increased | difference | `measured` |
| Counter went down (reset, device swap) | power × time | `estimated` |
| Device has no counter, only power | power × time | `estimated` |
| Gap longer than 3 intervals | power × time across the gap | `gap_filled` |

The counter state is in the database, so another collector can continue without a jump
when one fails. NFR-03 (99.5 percent measured) is checked by the coverage report.

### 3.2 Tokens

The gateway (M5) sends aggregated usage per interval and API key: input, cache write,
cache read, output and reasoning tokens, requests and failed requests. The record is
idempotent on its natural key, so a gateway can send the same minute again. No prompt or
response content is ever stored (NFR-04). The endpoint `/api/v1/ingest/requests` accepts
OpenTelemetry GenAI attributes (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`,
...) and maps them.

Output-equivalent tokens: `EOT = output × w_out + reasoning × w_reason + input × w_in +
cache_write × w_cw + cache_read × w_cr` with the weights of the article (1, 1, 0.20, 0.25,
0.02) as versioned parameters. Useful EOT exclude the share of failed requests.

`usage_interval` and `request_usage` are evidence. Invoices, allocation, costs and exports
read `billable_usage_interval` (migration `0005`), where work counts once. Only database functions
write it (migration `0014`), and they check each window against the evidence. What cannot be
decided is listed with its reason in `usage_hold` and stops invoices and rate cards
([ADR-001](../remediation/decisions/ADR-001-usage-source-ownership.md)). A new source of a tenant is held
until an operator confirms it, and only its own accounts can send for it (`usage_source`,
`usage_source_account`). Two overlapping feeds are held until a policy says which one counts.

### 3.3 Allocation per hour (FR-06, NFR-01)

```mermaid
flowchart TB
  R["Rack energy (kWh)<br/>precedence: M2a rack feed > busway > M2 PDU/power shelf > sum of nodes"]
  N["Node energy M3 (BMC)"]
  G["GPU energy M4 (DCGM)"]
  A["gpu_assignment<br/>GPU -> deployment, valid from/to"]
  G -->|"by assignment"| DG["GPU kWh per deployment"]
  N -->|"M3 - M4 = node overhead,<br/>by GPU kWh or GPU count"| DN["node overhead per deployment"]
  R -->|"rack - sum(nodes) = rack pool<br/>(switches, PDU losses, fans),<br/>by node kWh"| DR["rack pool per deployment"]
  DG & DN & DR --> IT["IT kWh per deployment and hour<br/>sum = measured rack energy"]
  IT -->|"x PUE (measured M1 / sum of racks,<br/>else parameter)"| F["facility kWh"]
  IT --> J["J per useful EOT"]
  U["useful EOT per deployment"] --> J
  F --> APPS["per app, API key and tenant<br/>by EOT share"]
```

The allocation of an hour is recomputed and replaced, never added. The worker recomputes the
last `CTM_RECOMPUTE_HOURS` hours on each run, so late readings are picked up. Any past
period can be recomputed with `ctm allocate --start ... --end ...`; the parameters valid at
that time are used, because every parameter has a `valid_from` and is never overwritten
(FR-05).

### 3.4 Cost and price (FR-08)

| Component | Source | Distributed by |
|---|---|---|
| Depreciation, facility, operations, software (fixed per month) | `cost_pool` or parameters (workbook cells B6 to B39) | GPU hours of the deployment |
| Electricity | facility kWh × delivered price (energy + grid + levies + taxes) | facility kWh |
| Demand charge | peak rack kW × PUE × $/kW-month, prorated | facility kWh |
| Non-AI tools (T0, T1) | energy by kWh, fixed by share of useful EOT | |

Results: full cost per million useful EOT, energy share, J per useful EOT, and a price per
token class: `price = full cost per EOT × class weight × (1 + margin)`. A rate card is
published with a `valid_from` date and used by the invoice run.

### 3.5 Billing (FR-09)

Two contract types per tenant (`tenant_contract`):

- **token**: usage lines per deployment and token class at the rate card prices.
- **three_part**: capacity fee (reserved GPUs × price per month, prorated), usage fee, and an
  energy adjustment line: facility kWh × (current delivered price − base price in the
  contract), positive or negative. This is the tariff "that looks like a power bill".

An invoice starts as *draft*, can be recomputed, and becomes immutable when *finalized*
(database trigger). Every line has a trace: which hours, which deployments, which usage
and which meter readings with which quality flags. The CSV export carries the info
columns kWh and CO2e.

The database itself enforces these rules, also for direct SQL:

- A draft stores a fingerprint of its inputs. If usage, prices, energy, weights or the contract
  change, it cannot become final and must be created again.
- The total equals the sum of the lines, and no line of a final invoice can be added, changed or moved.
- Periods of final invoices of a tenant do not overlap. The only exception is a correction, which
  refers to the old invoice, credits its lines and charges the period again.
- When an invoice becomes final, the database freezes the evidence (`invoice_evidence`) and puts
  its digest into the audit chain. *Trace* shows this evidence, not today's data.

All writers take their locks in one order and wait at most 30 seconds (`CTM_LOCK_TIMEOUT_S`). If the
database is busy, the API answers with status 503 and `Retry-After`, and nothing was saved.

## 4. Data model

Migration `0001` is the schema v1.3 of the article, unchanged. Migration `0002` adds what
the application needs. Nothing of the article schema is removed, so the SQL examples of the
article still work. The later migrations protect the billing:

| Migration | Adds | Finding |
|---|---|---|
| `0003`, `0004` | usage scopes, producers, observations, policies and completion statements | F-01 |
| `0005`, `0006` | billing basis, holds, late usage, contradicting requests | F-01 |
| `0007` | protected lines and totals of final invoices | F-02, F-03 |
| `0008` | fingerprint of the inputs of a draft | F-04 |
| `0009` | corrections, no other overlapping periods | F-09 |
| `0010` | one lock order for all writers | F-05 |
| `0011` | frozen evidence of final invoices | F-06, F-07 |
| `0012` | origin of published prices | F-01 |
| `0013` | usage sources and their accounts | F-01 |
| `0014` | database functions for the billing basis and operator decisions | F-10 |

```mermaid
erDiagram
  site ||--o{ rack : has
  rack ||--o{ node : has
  node ||--o{ gpu : has
  site ||--o{ meter : "M1"
  rack ||--o{ meter : "M2a, M2, M6"
  node ||--o{ meter : "M3"
  gpu ||--o{ meter : "M4"
  meter ||--o{ meter_reading : "interval kWh + quality"
  adapter_instance ||--o{ meter : reads
  gpu ||--o{ gpu_assignment : "valid from/to"
  deployment ||--o{ gpu_assignment : runs
  tenant ||--o{ app : owns
  app ||--o{ api_key : uses
  api_key ||--o{ usage_interval : "tokens per class"
  deployment ||--o{ usage_interval : serves
  deployment ||--o{ deployment_energy : "per hour"
  tenant ||--o{ tenant_contract : "token / three_part"
  tenant ||--o{ invoice : receives
  invoice ||--o{ invoice_line : contains
  rate_card }o--|| deployment : prices
  characteristic_def ||--o{ deployment : "describes attributes"
```

| Group | Tables |
|---|---|
| Registry | `site, rack, node, gpu, meter, deployment, gpu_assignment, tenant, app, api_key` |
| Measurement | `meter_reading, meter_counter_state, adapter_instance, adapter_status, pue_reading` |
| Usage | `request_usage` (per request, optional), `usage_interval` (aggregated, from the gateway), `billable_usage_interval` (billable), `usage_hold` (undecided), `usage_source` and `usage_source_account` (who may send), `usage_source_policy`, `usage_coverage`, `usage_change` (late), `usage_request_conflict` |
| Parameters | `parameter, token_weight, power_price, cost_pool, route_policy` |
| Results | `deployment_energy, rate_card, invoice, rate_card_source, invoice_line, invoice_evidence, shadow_eval` |
| Extensions | `characteristic_def, tenant_contract, principal, job_run, alert, audit_log` |
| Views | `v_request_eot, v_request_energy, v_kpi_deployment_daily, v_tenant_app_monthly, v_meter_gap_daily, v_router_input_hourly, v_route_mix_daily, v_usage_eot, v_usage_energy, v_billable_usage_eot, v_billable_usage_energy` |

### 4.1 Extensible characteristics

Models and non-AI tools differ in many ways: parameter count, quantization, context length,
GPU type, tokens per second, accuracy on a benchmark, model type of a GBDT, cache hit rate,
cost per call of an external API. These are not columns. Each `deployment` and `app` has an
`attributes` JSON document, and the table `characteristic_def` describes the allowed keys:

| Field | Meaning |
|---|---|
| `key`, `entity` | name and table (`deployment` or `app`) |
| `label_en`, `label_de` | labels in the UI |
| `datatype` | number, integer, text, boolean, enum (with `enum_values`) |
| `unit`, `applies_to_kinds` | unit and the kinds it applies to (llm, ml, rules, cache, external_api, ...) |
| `required`, `sort_order` | validation and display |

The API validates every write against these definitions. A new characteristic is one row:
no migration, no code change, and it appears in the catalog page and in exports.

The router tier (`T0` no model, `T1` classical ML, `T2` small language model, `T3` large
language model, `T4` reasoning and tools) and the `kind` are fields of the deployment, so the router views of the
article (`v_router_input_hourly`, `v_route_mix_daily`) work for AI and non-AI tools alike.

## 5. Tenants, roles and security

```mermaid
flowchart LR
  T["Bearer token"] -->|"SHA-256 lookup"| P["principal<br/>role, tenant"]
  P -->|"each transaction:<br/>set_config('ctm.role'),<br/>set_config('ctm.tenant_id')"| DB[("PostgreSQL<br/>row-level security<br/>FORCE RLS")]
```

| Role | Scope | Can |
|---|---|---|
| operator | global | everything: registry, meters, adapters, parameters, jobs |
| finance | global | costs, rate cards, contracts, invoices |
| auditor | global | read everything, verify the audit chain |
| tenant_admin | one tenant | read own usage and invoices; manage own apps, API keys and route policies |
| tenant_viewer | one tenant | read own usage and invoices |
| ingest | global, write only | send usage records (gateway) |

- **Tenant isolation (NFR-05)** is enforced by PostgreSQL row-level security on all tables
  with a tenant, with `FORCE ROW LEVEL SECURITY`, and the views run with
  `security_invoker`. A bug in the API cannot leak another tenant's rows. The application's
  database role must **not** be a superuser (superusers bypass RLS); the readiness check
  warns if it is.
- **Database accounts (F-10)**: the owner `ctm` is used only by the migration and the seed. API, worker and
  collector connect as `ctm_api`, `ctm_worker` and `ctm_collector`. They own no tables, so they cannot
  switch off a trigger or row-level security. `src/ctm/accounts.py` lists their rights, and `ctm migrate`
  applies them. Database functions write the billing basis, and check the token of an operator for decisions.
  Docker Compose uses the accounts always, Helm with `database.separateAccounts=true`
  ([operations.md](operations.md), section 3.5).
- **Audit (NFR-06)**: triggers write every insert, update and delete of registry, parameters,
  contracts, invoices and principals to `audit_log`, together with every job run. Each entry
  contains the SHA-256 of the previous one. `GET /api/v1/audit/verify` recomputes the chain.
  The log is append-only (update and delete are blocked by a trigger).
- **Tokens** are stored only as SHA-256. Create them with `ctm create-principal`.
- **Telemetry (NFR-04)**: collectors need read-only accounts on the meters and should run in
  the out-of-band network only. The Helm chart restricts their egress with a NetworkPolicy.

## 6. High availability

```mermaid
flowchart TB
  LB["Ingress / load balancer"] --> A1["API pod 1"] & A2["API pod 2"] & A3["API pod 3"]
  A1 & A2 & A3 --> PB["PgBouncer pooler x2<br/>(transaction mode)"]
  PB --> PRI[("Primary")]
  W1["Worker 1 (leader)"] --> PRI
  W2["Worker 2 (standby)"] -.-> PRI
  C1["Collector 1<br/>leases adapters a, c"] --> PRI
  C2["Collector 2<br/>leases adapters b, d"] --> PRI
  PRI == "synchronous<br/>(ANY 1)" ==> R1[("Replica 1")]
  PRI == "synchronous" ==> R2[("Replica 2")]
  subgraph Zones["spread over zones and nodes"]
    A1
    A2
    A3
  end
```

| Component | How it survives a failure |
|---|---|
| API | stateless, 3 replicas over zones, PodDisruptionBudget `minAvailable: 2`, readiness check on database and schema version |
| Worker | all replicas run; only the holder of a PostgreSQL advisory lock works. The lock lives in the session: if the pod or its connection dies, the lock is released and the other worker takes over within one interval. All jobs are idempotent (recompute and replace). |
| Collector | each adapter instance is leased by exactly one collector through a session advisory lock. Collectors that hold no lease try to take free ones every tick. Failover tested: about 20 seconds. The counter state is in the database, so no energy is lost or counted twice. |
| Database | CloudNativePG cluster with 3 instances, synchronous replication `ANY 1` with `dataDurability: required`: a commit is confirmed only when one replica has it. Automatic failover, switchover on updates. Backups as volume snapshots or with the Barman Cloud plugin to object storage, with point-in-time recovery. |
| Meters | a meter that cannot be read leads to `gap_filled` intervals and a coverage alert, never to silently missing energy. |

Connections: the API goes through PgBouncer in transaction mode (prepared statements are
switched off with `CTM_DB_DISABLE_PREPARE=true`). Collectors, worker and migrations need
session features (advisory locks) and connect directly to the primary service (`-rw`).

## 7. Software lifecycle and zero-downtime updates

```mermaid
flowchart LR
  PR["Pull request"] --> CI["CI: ruff, pytest with PostgreSQL,<br/>image build, helm lint"]
  CI --> TAG["Tag vX.Y.Z"]
  TAG --> REL["Release: image to GHCR,<br/>Helm chart package"]
  REL --> STG["helm upgrade on staging"]
  STG --> PROD["helm upgrade on production"]
  PROD -->|"problem"| RB["helm rollback<br/>(schema stays compatible)"]
```

- **Versions**: semantic versioning. The image tag equals the chart `appVersion`.
- **Migrations**: forward only, numbered SQL files, applied by `ctm migrate` under an
  advisory lock, recorded with a checksum in `schema_migrations`. If a migration file was
  changed after it was applied, or is missing, `ctm migrate` stops: never edit an applied migration,
  add a new one.
- **Expand and contract**: a release may only *add* (tables, nullable columns, views). Code
  of version N must run on schema N+1. Removing old columns happens one release later,
  after no running code uses them. This makes a rolling update and a rollback safe.
- **Order of an upgrade** (Helm): the migration job runs as a `pre-upgrade` hook. Only when
  it succeeds are the Deployments updated, one pod at a time (`maxSurge: 1`,
  `maxUnavailable: 0`). A new API pod receives traffic only when `/healthz/ready` is green,
  which requires the database and at least the schema version this code needs
  (`SCHEMA_VERSION_REQUIRED`). Old pods get a `preStop` delay so the load balancer removes
  them before they stop.
- **Database updates**: CloudNativePG updates replicas first and then switches the primary
  over (`primaryUpdateMethod: switchover`): a few seconds of reconnects, no data loss.
- **Rollback**: `helm rollback` returns to the previous image. The schema stays, which is
  safe because of expand and contract.

Details and commands: [operations.md](operations.md).

## 8. Observability

| Endpoint | Content |
|---|---|
| `/healthz/live` | process is alive |
| `/healthz/ready` | database reachable, schema version sufficient, warnings (for example superuser role) |
| `/metrics` (API, port 8080) | Prometheus: API latency per route, ingested usage rows |
| `:9100/metrics` (collector, worker) | samples and errors per adapter, worker runs per job and status, `ctm_worker_is_leader` |
| `adapter_status` table and *Meters* page | last read, last error, owner instance per adapter |
| `job_run` table | every worker job with duration and result |
| `alert` table and dashboard | meter gap, coverage, PUE plausibility, held usage, late usage, outdated rate card |
| `GET /api/v1/audit/verify` | audit chain, evidence of final invoices, rights of the database account |

## 9. Requirements traceability

| ID | Status in 0.2.0 |
|---|---|
| FR-01 Registry with relations and valid-from | done (registry API, `valid_from/valid_to` on meters and assignments; DCIM/CMDB import via API) |
| FR-02 SNMP, Modbus, OPC UA, Redfish, DCGM, gateway, OTel | done except OPC UA (write it as an adapter plugin) |
| FR-03 Quality flag per interval | done |
| FR-04 Meter gap per rack and against the facility meter, alerts | done |
| FR-05 Versioned parameters, never overwritten | done |
| FR-06 Hourly allocation per deployment, tool, key, tenant, reproducible | done |
| FR-07 Calibration runs | open (roadmap) |
| FR-08 Rate cards, three-part tariff | done |
| FR-09 Invoices, ERP export, traceability | done (CSV) |
| FR-10 Tenant view | done (web UI, API, CSV) |
| FR-11 Operations KPIs | done (dashboard) |
| FR-12 CO2e | partly (info column per invoice line from one emission factor parameter) |
| NFR-01 Allocated = measured rack energy | done, covered by tests |
| NFR-02 Clocks, UTC intervals | UTC intervals done; clock sync is an operations task (NTP/PTP) |
| NFR-03 99.5 % measured | coverage report and alert |
| NFR-04 Out-of-band, read-only, no content | no content stored; network and accounts: operations (NetworkPolicy in chart) |
| NFR-05 Tenant isolation | done (row-level security) |
| NFR-06 Immutable log | done (hash chain, verify) |
| NFR-07 Retention | open (no automatic retention yet) |
| NFR-08 100 racks, 10 M requests/day, daily partitions | open (no partitioning yet; aggregated usage keeps volumes small) |
