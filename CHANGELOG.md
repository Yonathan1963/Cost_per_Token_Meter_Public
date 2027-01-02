# Changelog

All notable changes are documented here. Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-28

This version corrects all ten documented findings F-01 to F-10. The database schema goes from 2 to 14. Make a
backup before the update, see section 4.6 of the operations guide.

### Added

- Corrections of final invoices, on the Invoices page and with
  `POST /api/v1/invoices/{id}/correction`. The CSV export has a new last column `corrects`.
- Alert `stale_rate_card` if usage, energy or cost changed since a rate card was published, and its
  prices would differ by more than 1 percent today.
- Usage sources on the page Audit & jobs and with `/api/v1/usage/sources`. A new source of a tenant is held
  until an operator confirms it, and only its own accounts can send for it (F-01).
- `GET /api/v1/audit/verify` also checks the evidence of all final invoices (`invoice_evidence`).

- One database account per service: `ctm_api`, `ctm_worker` and `ctm_collector` own no tables, so a service can
  no longer switch off the protection of final invoices and the audit log (F-10). Database functions write the billing
  basis and check operator decisions, and the API cannot read token hashes (migration 0014). `ctm migrate` sets their
  rights, `GET /api/v1/audit/verify` reports `database_account`. See the
  [report](docs/remediation/regression/F-10/DATABASE-ACCOUNTS-REPORT.md).
- `deploy/cnpg-operator`: values and a patch for the CloudNativePG operator. Three operators, and
  each waits for the Kubernetes API before it starts (F-08). They are replaced one after the other, so an update also
  works if every node already has an operator. See the
  [report](docs/remediation/regression/F-08/OPERATOR-STARTUP-REPORT.md).
- `deploy/lab`: a test installation for Docker Desktop and a program that checks the whole application in a
  cluster. See the [report](docs/remediation/regression/CLUSTER-CHECK-REPORT.md).
- An index of the [architecture decisions](docs/remediation/decisions/README.md) and of the
  [regression reports](docs/remediation/regression/README.md).
- The web interface shows its version at the bottom of every page.

### Changed

- `ctm migrate` no longer creates the bootstrap operator, and the Helm migration job no
  longer receives its token (Docker Compose still passes it, unused). The API
  creates it at startup and retries until the schema exists. `ctm seed` is unchanged.
- `ctm migrate` run from a console reports a failure in one line without details and
  exits with 1, or with 130 after an interruption.

### Fixed

- Usage that two feeds report for the same work is no longer billed twice (F-01).
  Overlapping feeds are held until an operator decides which one counts. See
  section 14 of the user guide and the
  [report](docs/remediation/regression/F-01/BILLING-BASIS-REPORT.md).
- A draft whose usage, prices, energy, weights or contract changed can no longer be finalized,
  also not by direct SQL and not if the amount stayed the same (F-04). See the
  [report](docs/remediation/regression/F-04/DRAFT-BASIS-REPORT.md).
- Two final invoices of a tenant can no longer charge the same period, unless one corrects
  the other (F-09). See the
  [report](docs/remediation/regression/F-09/CORRECTIONS-REPORT.md).
- *Trace* of a final invoice shows the evidence that was frozen with it, no longer the live data (F-06).
  Only the database writes this evidence, and every reader checks it (F-07). See the
  [report](docs/remediation/regression/F-06-F-07/EVIDENCE-REPORT.md).
- Concurrent writers no longer end in a deadlock, for example two gateways that send the same
  records, or two sessions that finalize one invoice (F-05). See the
  [report](docs/remediation/regression/F-05/LOCK-ORDER-REPORT.md).
- The API answers with status 503 and `Retry-After` if the database is busy. Before, the
  ingest endpoints answered 422, so a gateway could drop its data.
- Late or corrected meter readings now count when an invoice is created or finalized.
- A request that is sent again with other content is no longer ignored. Its hour is held
  until an operator keeps the first or takes the second version (`/usage/conflicts`).
- Usage that arrives after an invoice became final raises the alert `late_usage`. The
  worker now also recomputes older hours whose usage or policy changed.
- An invoice of metered hours that were never allocated is no longer billed with 0 kWh.
- Lines can no longer be added to a final invoice or moved into it, also not by direct SQL (F-02).
- An invoice can only become final if its total equals the sum of its lines, every line has
  an amount and there is at least one line (F-03). See the
  [report](docs/remediation/regression/F-02-F-03/INVOICE-INTEGRITY-REPORT.md).
- A rate card is refused if usage, energy or cost changed since its prices were computed.

### Compatibility

- Separate database accounts: Docker Compose creates them on the next `docker compose up`, also for an existing
  database. With Helm they are off until you set `database.separateAccounts=true` in a second upgrade; until then
  all services keep using `ctm` and log a warning. See section 3.5 of the operations guide.
- Migrations 0005 and 0006 are required and additive. The database itself now refuses to
  finalize an invoice while usage of its period is held or not judged. Hours in which feeds overlap are held
  after the upgrade and block new invoices for them. Final invoices do not change.
- Migration 0007 is required. SQL scripts that finalize an invoice must set `finalized_at`.
  Invoices that are already final are not checked; the report contains a query for them.
- Migration 0008 is required. Drafts from before the upgrade must be created again.
- Migration 0009 is required. Final invoices that already overlap stay as they are.
- Migration 0010 is required. A statement waits at most 30 seconds for a lock
  (`CTM_LOCK_TIMEOUT_S`).
- Migration 0011 is required. Drafts from before the upgrade must be created again. Invoices that are
  already final get no evidence, and `/invoices/{id}/trace` says so. `?live=true` returns the live data.
  For final invoices the trace has usage per hour instead of single records.
- Migration 0012 is required. Rate cards that are already published are not checked for the new alert.
- Migration 0013 is required. Existing sources keep counting, and all active `ingest` accounts may still send
  for them. New sources, also those of a new tenant, need one confirmation. The ingest endpoints answer 403 if
  an account sends under the name of another account's source.
- `/ingest/usage` rejects the sources `request_rollup` and `workbook`, and intervals
  longer than one day.

## [0.1.1] - 2026-12-15

### Fixed

- Fixed a JavaScript keyboard event handler that prevented
  users from entering authentication tokens in the web UI.
- Enforced LF line endings for shell scripts through
  .gitattributes to ensure compatibility with Linux-based
  Docker containers on Windows hosts.

### Tested Environment

- Windows 11 Pro 25H2 (Build 26200.10251)
- AMD Ryzen AI 9 HX 370
- WSL 3.0.5 (WSL 2)
- Docker Desktop 4.102.0
- Docker Engine 29.10.1
- Docker Compose 5.8.1
- Python 3.12.16
- PostgreSQL 16.16

### Compatibility

- No database schema changes.
- No API changes.
- No database migration required for these fixes.

## [0.1.0] - 2026-12-15

First public draft, companion to the Special Edition "What Does a Token Really Cost?".

### Added
- PostgreSQL schema v1.3 of the article (migration 0001) and application extensions (0002):
  versioned parameters, extensible characteristics, adapters, tenants with row-level
  security, contracts, accounts, job log, alerts, hash-chained audit log.
- Collector with adapters for Redfish, NVIDIA DCGM exporter, Modbus TCP, SNMP v2c and a
  simulator; plugin entry point `ctm.adapters`; adapter leases for high availability.
- Hourly allocation (GPU, node overhead, rack pool, PUE), full cost, prices per token
  class, rate cards, token and three-part tariff, invoices with trace and CSV export.
- Data quality: quality flags, meter gap, coverage, PUE plausibility, alerts.
- Router views and route policies for tiers T0 to T4.
- Import and export of the companion workbook v1.5.
- Web UI in English and German; REST API with OpenAPI.
- Device simulator service (Redfish, DCGM, Modbus TCP, SNMP, gateway push).
- Docker Compose for local tests; Helm chart with CloudNativePG, PgBouncer, rolling
  updates, PodDisruptionBudgets, NetworkPolicies, Prometheus monitors.
- Documentation in English and German.

### Not yet included
- OPC UA adapter, SNMPv3, calibration runs of token weights (article Appendix C),
  partitioning and automatic retention, CO2e per hour with time-varying emission factors.
