# Voraussetzungen

[English](../en/prerequisites.md) · [README](../../README.de.md)

## 1. Lokal ausprobieren (Demo)

| Was | Version | Hinweis |
|---|---|---|
| Docker Engine oder Docker Desktop | 24 oder neuer | Linux, macOS (Intel oder Apple Silicon) oder Windows mit WSL 2 |
| Docker Compose | v2 (`docker compose`) | in Docker Desktop enthalten |
| Freier Arbeitsspeicher | 2 GB | PostgreSQL, API, Worker, 2 Collectors, Simulator |
| Freier Port | 8080 auf localhost | bei Bedarf in `docker-compose.yml` ändern |
| Browser | aktueller Chrome, Edge, Firefox oder Safari | |
| Excel oder LibreOffice | optional | zum Öffnen des Workbook-Exports |

Einmalig wird Internetzugang gebraucht, um die Basis-Images (`python:3.12-slim`,
`postgres:16-alpine`) und beim Build die Python-Pakete zu laden.

Hinter einem Firmen-Proxy mit eigenem TLS-Zertifikat kann `pip install` im Docker-Build mit
einem Zertifikatsfehler abbrechen. Dann das Firmen-CA-Zertifikat in den Build aufnehmen (z. B.
über `PIP_CERT`) oder auf einem Rechner ohne diesen Proxy bauen.

## 2. Entwickeln oder ohne Docker betreiben

| Was | Version |
|---|---|
| Python | 3.11, 3.12 oder 3.13 |
| PostgreSQL | 15 oder 16 (16 ist getestet) |
| Python-Pakete | werden mit `pip install -e ".[dev]"` installiert: FastAPI, uvicorn, psycopg 3 mit Pool, openpyxl, httpx, prometheus-client, python-multipart; pytest und ruff für die Entwicklung |

Die Datenbankrolle der Anwendung muss Eigentümerin der Datenbank sein, darf aber **kein**
Superuser sein, sonst greift die Row-Level Security nicht. `db/init/01-roles.sh` zeigt, wie
sie angelegt wird.

## 3. Produktion auf Kubernetes (Hochverfügbarkeit)

| Was | Version / Größe | Hinweis |
|---|---|---|
| Kubernetes | 1.29 oder neuer | mindestens 3 Worker-Knoten, idealerweise in 3 Zonen |
| Helm | 3.14 oder neuer | |
| CloudNativePG-Operator | 1.26 oder neuer | für `database.mode: cnpg`; alternativ ein externes PostgreSQL 15+ mit HA |
| Storage Class | mit Volume Snapshots für Backups | zum Start 20 GiB Daten + 5 GiB WAL pro Instanz |
| Ingress-Controller | beliebig (NGINX, Traefik, ...) | mit TLS-Zertifikat |
| Prometheus-Operator | optional | für ServiceMonitor, PodMonitor und den Datenbank-PodMonitor |
| Object Storage | optional | S3, Azure Blob oder GCS für Backups mit dem Barman-Cloud-Plugin |
| Container-Registry | GHCR oder eigene | das Chart erwartet das Image `ghcr.io/<owner>/cost-per-token-meter` |

Startgröße pro Replikat (Requests): API 200 m CPU / 256 MiB, Worker 100 m / 256 MiB,
Collector 100 m / 128 MiB, PostgreSQL 500 m / 1 GiB. Das Demo-Rack mit 44 Zählern (GPUs alle
10 s, die übrigen alle 30 bis 60 s) schrieb im lokalen Test rund 110.000 Messwerte pro Tag,
etwa 20 MB pro Tag einschließlich Indizes. Vor dem Ausbau auf viele Racks messen.

## 4. Zähler und Netz (für echte Daten)

| Messpunkt | Typisches Gerät | Protokoll | Am Gerät nötig |
|---|---|---|---|
| M1 Facility | Netzanalysator in der Hauptverteilung oder USV | Modbus TCP | IP-Adresse, Unit-ID, Registerliste aus dem Handbuch |
| M2a Rack-Zuleitung | Abgangskasten oder Abzweigzähler an der Stromschiene | Modbus TCP oder SNMP | Registerliste oder MIB |
| M2 Rack-PDU / Power Shelf | intelligente PDU, Power-Shelf-Controller | SNMP v2c oder Redfish | lesende Community oder lesendes Konto |
| M3 Server | BMC (iDRAC, iLO, XCC, OpenBMC) | Redfish | lesendes Konto, Sensor `EnergykWh` oder `PowerWatts` |
| M4 GPU | NVIDIA dcgm-exporter | Prometheus-Text | Feld `DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION` aktiviert |
| M5 Tokens | KI-Gateway (LiteLLM, Kong, Envoy, eigenes) | HTTPS-Push | ein `ingest`-Token dieser Anwendung |
| M6 Wärme | Wärmemengenzähler der CDU oder des Rücktür-Kühlers | Modbus TCP | Registerliste |

- Die Collectors brauchen Zugang zum Out-of-Band-Managementnetz; sonst braucht ihn niemand.
  Nur lesende Konten verwenden.
- Die Uhren aller Geräte und der Collector-Hosts müssen synchron laufen (NTP, besser PTP); die
  Anwendung arbeitet in UTC.
- Die Zähler müssen für den Zweck geeignet sein. Für Rechnungen an Dritte kann das Mess- und
  Eichrecht zugelassene und geeichte Zähler verlangen (in Deutschland § 33 MessEG, in der EU
  die Messgeräterichtlinie MID). Diese Software ersetzt das nicht.

## 5. Kenntnisse

Für die Demo musst du nicht programmieren. Um eigene Zähler anzubinden, pflegst du
Stammdaten in der Web-Oberfläche oder über die API und brauchst die Registerliste oder den
Redfish-Pfad deiner Geräte. Für einen neuen Adapter genügen Python-Grundkenntnisse (siehe
[adapters.md](adapters.md)). Der HA-Betrieb setzt Erfahrung mit Kubernetes und PostgreSQL
voraus.
