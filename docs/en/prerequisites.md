# Prerequisites

[Deutsch](../de/prerequisites.md) · [README](../../README.md)

## 1. Try it locally (demo)

| What | Version | Note |
|---|---|---|
| Docker Engine or Docker Desktop | 24 or newer | Linux, macOS (Intel or Apple silicon) or Windows with WSL 2 |
| Docker Compose | v2 (`docker compose`) | included in Docker Desktop |
| Free memory | 2 GB | PostgreSQL, API, worker, 2 collectors, simulator |
| Free port | 8080 on localhost | change in `docker-compose.yml` if needed |
| Browser | current Chrome, Edge, Firefox or Safari | |
| Excel or LibreOffice | optional | to open the workbook export |

Internet access is needed once, to pull the base images (`python:3.12-slim`,
`postgres:16-alpine`) and the Python packages during the build.

Behind a corporate proxy with its own TLS certificate, the `pip install` in the Docker
build may fail with a certificate error. Add your company CA to the build (for example with
`PIP_CERT`) or build on a machine without the proxy.

## 2. Develop or run without Docker

| What | Version |
|---|---|
| Python | 3.11, 3.12 or 3.13 |
| PostgreSQL | 15 or 16 (16 is tested) |
| Python packages | installed by `pip install -e ".[dev]"`: FastAPI, uvicorn, psycopg 3 with pool, openpyxl, httpx, prometheus-client, python-multipart; pytest and ruff for development |

The database role of the application must own the database but must **not** be a
superuser, otherwise row-level security does not apply. `db/init/01-roles.sh` shows how to
create it.

## 3. Production on Kubernetes (high availability)

| What | Version / size | Note |
|---|---|---|
| Kubernetes | 1.29 or newer | at least 3 worker nodes, ideally in 3 zones |
| Helm | 3.14 or newer | |
| CloudNativePG operator | 1.26 or newer | for `database.mode: cnpg`; or an external PostgreSQL 15+ with HA |
| Storage class | with volume snapshots for backups | 20 GiB data + 5 GiB WAL per instance to start |
| Ingress controller | any (NGINX, Traefik, ...) | with TLS certificate |
| Prometheus operator | optional | for ServiceMonitor, PodMonitor and the database PodMonitor |
| Object storage | optional | S3, Azure Blob or GCS for backups with the Barman Cloud plugin |
| Container registry | GHCR or your own | the chart expects the image `ghcr.io/<owner>/cost-per-token-meter` |

Starting size per replica (requests): API 200 m CPU / 256 MiB, worker 100 m / 256 MiB,
collector 100 m / 128 MiB, PostgreSQL 500 m / 1 GiB. The demo rack with 44 meters (GPUs
every 10 s, the rest every 30 to 60 s) wrote about 110,000 readings a day in the local test,
about 20 MB a day including indexes. Measure before you scale to many racks.

## 4. Meters and network (for real data)

| Meter point | Typical device | Protocol | Needed on the device |
|---|---|---|---|
| M1 facility | power analyzer in the switchboard or UPS | Modbus TCP | IP address, unit id, register map from the manual |
| M2a rack feed | tap-off or branch meter on the busway | Modbus TCP or SNMP | register map or MIB |
| M2 rack PDU / power shelf | intelligent PDU, power shelf controller | SNMP v2c or Redfish | read-only community or account |
| M3 server | BMC (iDRAC, iLO, XCC, OpenBMC) | Redfish | read-only account, `EnergykWh` or `PowerWatts` sensor |
| M4 GPU | NVIDIA dcgm-exporter | Prometheus text | the field `DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION` enabled |
| M5 tokens | AI gateway (LiteLLM, Kong, Envoy, own) | HTTPS push | an `ingest` token of this application |
| M6 heat | heat meter of the CDU or rear-door heat exchanger | Modbus TCP | register map |

- The collectors need network access to the out-of-band management network, but nothing
  else needs it. Use read-only accounts only.
- Clocks of all devices and of the collector hosts must be synchronized (NTP, better PTP);
  the application works with UTC.
- The meters must be fit for the purpose. For invoices to third parties, metrology law may
  require approved and verified meters (in Germany § 33 MessEG, in the EU the Measuring
  Instruments Directive). This software does not replace that.

## 5. Skills

You do not need to program to use the demo. To connect your own meters, you need to edit
registry entries in the web UI or through the API and know the register map or Redfish path
of your devices. To write a new adapter, basic Python is enough (see
[adapters.md](adapters.md)). Running the HA setup needs Kubernetes and PostgreSQL operations
experience.
