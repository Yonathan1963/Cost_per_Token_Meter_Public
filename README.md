# Cost per Token Meter

**What does a token really cost?** This is a draft application that answers the
question for an AI data center: it reads the energy meters from the facility down to
the GPU (M1 to M6), counts the tokens per tool, allocates energy and the full cost
every hour, prices it, and creates traceable invoices per tenant.

It is the companion application to the Special Edition *"What Does a Token Really
Cost?"* of the article series *AI Infrastructure and Request Processing* by
Antonius Klein. It uses the article's PostgreSQL schema (v1.3) and the logic,
import and export of the companion workbook (v1.5).

<!-- Add your LinkedIn link here, for example:
     Author: [Antonius Klein](https://www.linkedin.com/in/...) -->

[Deutsche Version](README.de.md)

![Dashboard](docs/images/en-dashboard.png)

> **Draft, no warranty.** MIT License. Not a legal-for-trade metering system.
> See [DISCLAIMER.md](DISCLAIMER.md) before you use any number for an invoice.

## What it does

| Area | What you get |
|---|---|
| Meters M1 to M6 | Pluggable adapters: Redfish (BMC, PDU, power shelf), NVIDIA DCGM exporter, Modbus TCP (switchboard, tap-off, heat meter), SNMP v2c (PDU), built-in simulator. Write your own adapter in about 30 lines. |
| Tokens | Gateway push API and OpenTelemetry `gen_ai.usage.*` mapping. Token classes input, cache write, cache read, output, reasoning, weighted to output-equivalent tokens (EOT). |
| Allocation | Hourly per rack, deployment, tool (app), API key and tenant. The allocated IT energy of every hour equals the measured rack energy (NFR-01). Facility energy by measured or configured PUE. |
| Cost and price | Full cost stack (depreciation, facility, electricity, demand charge, operations), J and $ per useful EOT, rate card with margin. |
| Billing | Token tariff or three-part tariff (capacity, usage, energy adjustment). Draft, finalize (immutable, with frozen evidence), correction of a final invoice, trace every line back to readings and usage, CSV export for the ERP. |
| Billing protection | Usage counts once. New sources and overlapping feeds are held until an operator decides. Outdated drafts, wrong totals and overlapping periods are refused by the database itself. |
| Data quality | Quality flag per interval (measured, estimated, gap-filled), meter gap per rack, coverage, PUE plausibility, alerts. |
| Router | Tiers T0 (no model) to T4 (large reasoning model), route policies, mix and cost per tier: the input for a cost-aware router. |
| Extensible | Characteristics of models and non-AI tools (GBDT, rules, cache, ...) are data, not code: add any attribute in the catalog. |
| Tenants | Row-level security in PostgreSQL. Each tenant sees only its own usage, invoices and apps. |
| Database accounts | API, worker and collector each have their own account, and none of them owns the tables (automatic with Docker Compose, one setting with Helm). |
| Audit | Hash-chained, append-only audit log of every change and every recalculation, with a verify function. |
| Workbook | Import the sample day of the workbook, export into the workbook template (formulas recalculate in Excel) or as a flat file. |
| Operations | One container image, stateless API, leader-elected worker, leased collectors, Helm chart with PostgreSQL HA (CloudNativePG), rolling updates without downtime. |
| Languages | Web UI and documentation in English and German. |

## Quick start (local, 5 minutes)

You need Docker with Docker Compose v2 ([prerequisites](docs/en/prerequisites.md)).

```bash
git clone https://github.com/Yonathan1963/Cost_per_Token_Meter_Public.git
cd Cost_per_Token_Meter_Public
docker compose up --build
```

### Demo credentials

Open <http://localhost:8080> and sign in with one of the demo tokens:

| Token | Role | Sees |
|---|---|---|
| `demo-operator-token` | operator | everything, can change everything |
| `demo-finance-token` | finance | costs, prices, invoices |
| `demo-auditor-token` | auditor | everything, read only |
| `demo-engineering-token` | tenant admin of tenant *engineering* | own usage and invoices only |
| `demo-cs-token` | tenant viewer of tenant *customer-service* | own usage and invoices only |

> **[KI-001 – Microsoft Edge sign-in](docs/en/known-issues.md)**
> If token entry fails in your existing Edge profile, open the demo in Firefox, Edge InPrivate or a new Edge profile without signing in to Microsoft.

### What happens at startup

The stack starts PostgreSQL, runs the migrations, loads the sample rack of the
article with two days of history, and starts the API with the web UI, the worker,
two collector replicas and a device simulator that speaks Redfish, DCGM, Modbus TCP
and SNMP like real meters. After a minute the dashboard shows about 2.0 J per useful
EOT for the large model and 0.4 J for the small one, as in the article.

Stop it with `docker compose down` (add `-v` to delete the data). To update an existing installation, see
[section 4.6 of the operations guide](docs/en/operations.md#46-update-a-docker-compose-installation).

The demo tokens are public. The port is bound to `localhost` only. Never use the
demo mode on a network.

## Documentation

| Document | English | Deutsch |
|---|---|---|
| Prerequisites | [docs/en/prerequisites.md](docs/en/prerequisites.md) | [docs/de/prerequisites.md](docs/de/prerequisites.md) |
| User guide | [docs/en/user-guide.md](docs/en/user-guide.md) | [docs/de/user-guide.md](docs/de/user-guide.md) |
| Architecture | [docs/en/architecture.md](docs/en/architecture.md) | [docs/de/architecture.md](docs/de/architecture.md) |
| Connecting meters M1 to M6 | [docs/en/adapters.md](docs/en/adapters.md) | [docs/de/adapters.md](docs/de/adapters.md) |
| Operations, HA and lifecycle | [docs/en/operations.md](docs/en/operations.md) | [docs/de/operations.md](docs/de/operations.md) |
| Known issues | [docs/en/known-issues.md](docs/en/known-issues.md) | [docs/de/known-issues.md](docs/de/known-issues.md) |
| Architecture decisions | [docs/remediation/decisions](docs/remediation/decisions/README.md) | |
| Regression reports | [docs/remediation/regression](docs/remediation/regression/README.md) | |

The REST API documents itself at <http://localhost:8080/docs> (OpenAPI).

## Technical validation and laboratory results

The technical validation of Cost per Token Meter covers seven test series
with 31 defined objectives. The experiments examine PostgreSQL replication,
high availability, automatic failover, client write continuity, concurrent
processing and billing integrity.

| Test series | Scope | PASS | FAIL | PARTIAL |
|---|---|---:|---:|---:|
| [HA-01](docs/validation/HA-01/README.md) | Replica replacement and storage persistence | 1 | 0 | 0 |
| [HA-02](docs/validation/HA-02/README.md) | Controlled primary switchover | 1 | 0 | 0 |
| [HA-03](docs/validation/HA-03/README.md) | Marker restore and automatic failover | 2 | 0 | 0 |
| [HA-04](docs/validation/HA-04/README.md) | Kubernetes worker failure | 1 | 0 | 0 |
| [HA-05](docs/validation/HA-05/README.md) | Client write behavior during failures | 5 | 0 | 0 |
| [HA-06](docs/validation/HA-06/README.md) | Operator and database availability | 6 | 1 | 0 |
| [HA-07](docs/validation/HA-07/history/README.md) | Invoice and billing integrity | 6 | 7 | 1 |
| **Total** | **31 test objectives** | **22** | **8** | **1** |

The laboratory documentation includes original test scripts, observed
results, troubleshooting records and SHA256 checksums.

The tests and the reviews after them led to ten documented findings. All ten are corrected
in the application: F-01 is closed, F-02 to F-10 are verified in a Docker Desktop cluster.
The table shows the original results and stays unchanged. The repeated tests are in the
[regression reports](docs/remediation/regression/README.md).

- [Validation overview](docs/validation/README.md)
- [Complete test matrix](docs/validation/TEST-MATRIX.md)
- [Findings and mitigation status](docs/validation/findings/FINDINGS.md)
- [Test environment and hardware](docs/validation/test-environment/TEST-ENVIRONMENT.md)
- [System requirements and operating profiles](docs/validation/REQUIREMENTS.md)
- [Invoice integrity final reconciliation](docs/validation/HA-07/HA-07.1z61/README.md)

**Scope and limitations.** Results reflect the documented laboratory
environment and test conditions. Several experiments deliberately
reproduce defects. All cluster nodes ran on one computer, with synthetic data. These results do not constitute production approval
or guarantee availability or recovery without data loss.

## Repository layout

```
src/ctm/            Python package (API, engine, adapters, simulator, workbook I/O)
src/ctm/static/     web UI (plain JavaScript, no build step)
db/migrations/      0001 = schema v1.3 of the article, 0002+ = application
db/init/            local database owner (non-superuser, so row-level security applies)
db/accounts/        one database account per service for Docker Compose
deploy/helm/        Helm chart for Kubernetes (HA)
deploy/cnpg-operator/  values and patch for the PostgreSQL operator
deploy/lab/         test installation and check program for Docker Desktop
workbook-template/  companion workbook v1.5, used for import and export
tests/              unit and integration tests (pytest, PostgreSQL)
docs/               documentation in English and German
```

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
docker run -d --name ctm-pg -e POSTGRES_PASSWORD=postgres -p 5432:5432 \
  -v "$PWD/db/init:/docker-entrypoint-initdb.d:ro" postgres:16-alpine
export CTM_DATABASE_URL=postgresql://ctm:ctm@localhost:5432/ctm
ctm migrate && ctm seed --demo --backfill-days 1
ctm api &  ctm worker &  ctm collector &
CTM_TEST_DATABASE_URL=$CTM_DATABASE_URL pytest   # with the accounts of db/accounts/create.sh (password = name) also F-10
ruff check src tests
```

## Status

Version 0.2.0 is a **draft**. Tested: unit and integration tests against PostgreSQL 16
(the workbook sample day reproduces the workbook's results), the full Docker Compose
stack including collector failover and the update from 0.1.0, and the Helm chart in a Docker Desktop
cluster with three workers and three PostgreSQL instances
([report](docs/remediation/regression/CLUSTER-CHECK-REPORT.md)). Not yet tested: a production cluster,
long load, a node failure while the application computes, and real meters (the protocol
adapters were tested against the built-in simulator only). Not yet implemented:
OPC UA adapter, calibration runs of token weights (Appendix C of the article), table
partitioning and automatic retention. See [CHANGELOG.md](CHANGELOG.md).

The development history is in a private repository. Commit hashes, pull request numbers and CI runs in the
reports refer to it, so some of these links do not open here.

## License

[MIT](LICENSE) © 2026 Antonius Klein. Provided "as is", without warranty of any kind.
German translation (not binding): [LICENSE.de.md](LICENSE.de.md).
