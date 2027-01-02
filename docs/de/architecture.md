# Architektur

[English](../en/architecture.md) · [README](../../README.de.md)

Dieses Dokument beschreibt den Aufbau des Cost per Token Meter: die Komponenten, den
Datenfluss von den Zählern M1 bis M6 bis zur Rechnungsposition, das Datenmodell, die
Berechnung, die Mandantentrennung, die Hochverfügbarkeit und den Software-Lifecycle.
Angaben in Klammern wie (FR-06) verweisen auf den Anforderungskatalog (Tabelle 10) des
Artikels *„What Does a Token Really Cost?“*.

## 1. Überblick

```mermaid
flowchart LR
  subgraph DC["Rechenzentrum (Out-of-Band-Netz)"]
    M1["M1 Facility-Zähler<br/>Hauptverteilung / USV"]
    M2a["M2a Rack-Zuleitung<br/>Abgangskasten"]
    M2["M2 Rack-PDU /<br/>Power Shelf"]
    M3["M3 BMC<br/>pro Server"]
    M4["M4 GPU<br/>DCGM Exporter"]
    M6["M6 Wärmemengenzähler<br/>CDU / Rücktür-Kühler"]
  end
  GW["M5 KI-Gateway<br/>Tokens pro Anfrage"]
  subgraph APP["Cost per Token Meter"]
    COL["Collector x2<br/>Adapter, Leases"]
    API["API + Web-UI x3<br/>zustandslos"]
    WRK["Worker x2<br/>Leader-Wahl"]
    DB[("PostgreSQL HA<br/>1 Primary + 2 synchrone Replikate")]
  end
  ERP["ERP / Finanzen"]
  USERS["Betrieb, Finanzen,<br/>Revision, Mandanten"]
  M1 & M2a & M6 -- Modbus TCP --> COL
  M2 -- SNMP / Redfish --> COL
  M3 -- Redfish --> COL
  M4 -- Prometheus /metrics --> COL
  GW -- "Push /api/v1/ingest" --> API
  COL --> DB
  API <--> DB
  WRK <--> DB
  USERS -- HTTPS --> API
  API -- CSV-Export --> ERP
```

Ein Container-Image läuft in fünf Rollen, gewählt über das Kommando:

| Rolle | Kommando | Replikate | Zustand | Zweck |
|---|---|---|---|---|
| API und Web-UI | `ctm api` | 3 (HPA möglich) | keiner | REST-API `/api/v1`, Web-Oberfläche, Token-Annahme, Health und Metriken |
| Worker | `ctm worker` | 2 (einer aktiv) | keiner | stündliches Rollup, Zuordnung, Kosten, Datenqualität, Alarme |
| Collector | `ctm collector` | 2 oder mehr | keiner | liest die Zähler über Adapter, schreibt Intervall-Energie |
| Migration | `ctm migrate` | Job | keiner | spielt Datenbank-Migrationen vor einem Update ein |
| Simulator | `ctm simulator` | nur Demo | keiner | verhält sich wie echte Zähler (Redfish, DCGM, Modbus, SNMP) und ein Gateway |

Der gesamte Zustand liegt in PostgreSQL. Jeder Pod darf jederzeit beendet werden.

## 2. Module

Die Anwendung folgt den zehn Modulen aus Abbildung 10 des Artikels.

| # | Modul (Artikel) | Umsetzung |
|---|---|---|
| 1 | Adapter | `ctm.adapters` (sim, redfish, dcgm, modbus, snmp, Plugin-Entry-Points), `ctm.collector`, `POST /api/v1/ingest/usage` und `/ingest/requests` (OpenTelemetry-Abbildung) |
| 2 | Messwerte und Datenqualität | `meter_reading` mit Qualitätskennzeichen, `ctm.engine.quality` (Messlücke, Abdeckung, PUE-Plausibilität), `alert` |
| 3 | Stammdaten | `site, rack, node, gpu, meter, deployment, app, api_key, tenant`, generische Registry-API mit Merkmalen |
| 4 | Parameter | `parameter` (versioniert, Geltung global, Standort oder Rack), `token_weight`, `power_price`, `cost_pool` (alle mit `valid_from`, nie überschrieben) |
| 5 | Zuordnungs-Engine | `ctm.engine.allocation` (stündlich, reproduzierbar), `deployment_energy` |
| 6 | Kalibrierung | noch nicht umgesetzt (Roadmap); Token-Gewichte werden als versionierte Parameter gepflegt |
| 7 | Bewertung | `ctm.engine.costing` (Vollkosten, Preis pro EOT, Preisblatt), `tenant_contract` (Token- oder dreiteiliger Tarif) |
| 8 | Rechnung und ERP-Export | `ctm.engine.billing` (Entwurf, Festschreiben, Rückverfolgung), CSV-Export |
| 9 | Portal, API, Dashboards | `ctm.api.main`, Web-Oberfläche in `src/ctm/static`, OpenAPI unter `/docs` |
| 10 | Audit, Sicherheit, Mandantentrennung | `audit_log` (Hash-Kette), Row-Level Security, Rollen und Tokens in `principal` |

## 3. Vom Zähler zur Rechnungsposition

```mermaid
sequenceDiagram
  autonumber
  participant Meter as Zähler (M1-M6)
  participant Col as Collector
  participant GW as Gateway (M5)
  participant DB as PostgreSQL
  participant Wrk as Worker (Leader)
  participant Fin as Finanzen
  loop jedes Intervall (z. B. 10 s bis 60 s)
    Col->>Meter: Zählerstand (kWh) und Leistung (W) lesen
    Col->>DB: meter_counter_state (letzter Zählerstand)
    Col->>DB: meter_reading pro Intervall, an Stundengrenzen geteilt, Qualitätskennzeichen
  end
  GW->>DB: usage_interval (Tokens pro Klasse, Anfragen, fehlgeschlagene) über die API
  loop jede Minute, letzte N Stunden erneut
    Wrk->>DB: Rollup request_usage -> Nutzung pro Stunde
    Wrk->>DB: Zuordnung -> deployment_energy (IT- und Facility-kWh, nützliche EOT)
    Wrk->>DB: Qualität -> Messlücke, Abdeckung, Alarme
  end
  Fin->>DB: Kosten berechnen, Preisblatt veröffentlichen
  Fin->>DB: Rechnung erstellen (Entwurf) -> festschreiben (unveränderlich)
  Fin->>DB: Position zurückverfolgen -> Messwerte und Nutzung, CSV-Export
```

### 3.1 Zählerstände statt Leistungswerte

Adapter lesen bevorzugt den kumulierten Energiezähler eines Geräts (kWh). Der Collector
speichert den letzten Zählerstand pro Zähler in `meter_counter_state` und schreibt die
Differenz als Intervall-Energie. Intervalle über eine Stundengrenze werden anteilig
geteilt, damit jede Stunde genau ihre Energie bekommt. Regeln:

| Situation | Ergebnis | Qualitätskennzeichen |
|---|---|---|
| Zählerstand gestiegen | Differenz | `measured` |
| Zählerstand gefallen (Reset, Gerätetausch) | Leistung × Zeit | `estimated` |
| Gerät hat keinen Zähler, nur Leistung | Leistung × Zeit | `estimated` |
| Lücke länger als 3 Intervalle | Leistung × Zeit über die Lücke | `gap_filled` |

Der Zählerstand liegt in der Datenbank. Fällt ein Collector aus, macht ein anderer ohne
Sprung weiter. NFR-03 (99,5 Prozent gemessen) prüft der Abdeckungsbericht.

### 3.2 Tokens

Das Gateway (M5) schickt aggregierte Nutzung pro Intervall und API-Key: Input-, Cache-Write-,
Cache-Read-, Output- und Reasoning-Tokens, Anfragen und fehlgeschlagene Anfragen. Der
Datensatz ist über seinen natürlichen Schlüssel idempotent; das Gateway darf dieselbe Minute
erneut senden. Prompt- oder Antwortinhalte werden nie gespeichert (NFR-04). Der Endpunkt
`/api/v1/ingest/requests` nimmt OpenTelemetry-GenAI-Attribute an
(`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, ...) und bildet sie ab.

Output-Äquivalent-Tokens: `EOT = output × w_out + reasoning × w_reason + input × w_in +
cache_write × w_cw + cache_read × w_cr` mit den Gewichten des Artikels (1; 1; 0,20; 0,25;
0,02) als versionierte Parameter. Nützliche EOT ziehen den Anteil fehlgeschlagener
Anfragen ab.

`usage_interval` und `request_usage` sind Nachweise. Rechnung, Verteilung, Kosten und Export
lesen `billable_usage_interval` (Migration `0005`): Dort zählt jede Arbeit einmal. Nur
Datenbankfunktionen schreiben sie (Migration `0014`) und prüfen jedes Zeitfenster gegen die Nachweise. Was sich
nicht entscheiden lässt, steht mit Grund in `usage_hold` und hält Rechnung und Preisblatt an
([ADR-001](../remediation/decisions/ADR-001-usage-source-ownership.md)). Eine neue Quelle eines Mandanten wird
angehalten, bis ein Operator sie bestätigt, und nur ihre eigenen Konten dürfen für sie senden
(`usage_source`, `usage_source_account`). Zwei überlappende Quellen werden angehalten, bis eine Regel
festlegt, welche zählt.

### 3.3 Zuordnung pro Stunde (FR-06, NFR-01)

```mermaid
flowchart TB
  R["Rack-Energie (kWh)<br/>Rangfolge: M2a Zuleitung > Stromschiene > M2 PDU/Power Shelf > Summe der Server"]
  N["Server-Energie M3 (BMC)"]
  G["GPU-Energie M4 (DCGM)"]
  A["gpu_assignment<br/>GPU -> Deployment, gültig von/bis"]
  G -->|"nach Zuweisung"| DG["GPU-kWh pro Deployment"]
  N -->|"M3 - M4 = Server-Overhead,<br/>nach GPU-kWh oder GPU-Anzahl"| DN["Server-Overhead pro Deployment"]
  R -->|"Rack - Summe(Server) = Rack-Pool<br/>(Switches, PDU-Verluste, Lüfter),<br/>nach Server-kWh"| DR["Rack-Pool pro Deployment"]
  DG & DN & DR --> IT["IT-kWh pro Deployment und Stunde<br/>Summe = gemessene Rack-Energie"]
  IT -->|"x PUE (gemessen M1 / Summe der Racks,<br/>sonst Parameter)"| F["Facility-kWh"]
  IT --> J["J pro nützlichem EOT"]
  U["nützliche EOT pro Deployment"] --> J
  F --> APPS["pro App, API-Key und Mandant<br/>nach EOT-Anteil"]
```

Die Zuordnung einer Stunde wird neu berechnet und ersetzt, nie addiert. Der Worker rechnet
bei jedem Lauf die letzten `CTM_RECOMPUTE_HOURS` Stunden neu, damit späte Messwerte
einfließen. Jeder vergangene Zeitraum lässt sich mit `ctm allocate --start ... --end ...`
neu berechnen; verwendet werden die damals gültigen Parameter, weil jeder Parameter ein
`valid_from` hat und nie überschrieben wird (FR-05).

### 3.4 Kosten und Preis (FR-08)

| Bestandteil | Quelle | Verteilt nach |
|---|---|---|
| Abschreibung, Facility, Betrieb, Software (fix pro Monat) | `cost_pool` oder Parameter (Workbook-Zellen B6 bis B39) | GPU-Stunden des Deployments |
| Strom | Facility-kWh × Lieferpreis (Energie + Netz + Umlagen + Steuern) | Facility-kWh |
| Leistungspreis | Spitzenlast Rack kW × PUE × $/kW-Monat, anteilig | Facility-kWh |
| Nicht-KI-Tools (T0, T1) | Energie nach kWh, Fixkosten nach Anteil nützlicher EOT | |

Ergebnisse: Vollkosten pro Million nützlicher EOT, Energieanteil, J pro nützlichem EOT und
ein Preis pro Token-Klasse: `Preis = Vollkosten pro EOT × Klassengewicht × (1 + Marge)`. Ein
Preisblatt wird mit `valid_from` veröffentlicht und vom Rechnungslauf verwendet.

### 3.5 Abrechnung (FR-09)

Zwei Vertragsarten pro Mandant (`tenant_contract`):

- **token**: Nutzungspositionen pro Deployment und Token-Klasse zu den Preisen des Preisblatts.
- **three_part**: Kapazitätsentgelt (reservierte GPUs × Preis pro Monat, anteilig),
  Nutzungsentgelt und eine Energiepreis-Anpassung: Facility-kWh × (aktueller Lieferpreis −
  Basispreis des Vertrags), positiv oder negativ. Das ist der Tarif, „der aussieht wie eine
  Stromrechnung“.

Eine Rechnung beginnt als *Entwurf*, kann neu berechnet werden und wird beim
*Festschreiben* unveränderlich (Datenbank-Trigger). Jede Position ist rückverfolgbar:
welche Stunden, welche Deployments, welche Nutzung und welche Messwerte mit
welchen Qualitätskennzeichen. Der CSV-Export enthält die Info-Spalten kWh und CO2e.

Die Datenbank selbst erzwingt diese Regeln, auch bei direktem SQL:

- Ein Entwurf speichert einen Fingerabdruck seiner Eingaben. Ändern sich Nutzung, Preise, Energie,
  Gewichte oder der Vertrag, lässt er sich nicht mehr festschreiben und muss neu erstellt werden.
- Der Gesamtbetrag ist die Summe der Positionen. Zu einer endgültigen Rechnung kann keine Position
  hinzukommen, sich ändern oder verschoben werden.
- Zeiträume endgültiger Rechnungen eines Mandanten überlappen nicht. Einzige Ausnahme ist eine
  Korrektur: Sie verweist auf die alte Rechnung, schreibt deren Positionen gut und rechnet den Zeitraum neu ab.
- Beim Festschreiben friert die Datenbank den Nachweis ein (`invoice_evidence`) und nimmt seine
  Prüfsumme in die Audit-Kette auf. *Trace* zeigt diesen Nachweis, nicht die Daten von heute.

Alle Schreiber nehmen ihre Sperren in einer Reihenfolge und warten höchstens 30 Sekunden
(`CTM_LOCK_TIMEOUT_S`). Ist die Datenbank ausgelastet, antwortet die API mit Status 503 und
`Retry-After`; gespeichert wurde dann nichts.

## 4. Datenmodell

Migration `0001` ist das Schema v1.3 des Artikels, unverändert. Migration `0002` ergänzt,
was die Anwendung braucht. Nichts aus dem Artikel-Schema wird entfernt; die SQL-Beispiele
des Artikels funktionieren weiter. Die späteren Migrationen schützen die Abrechnung:

| Migration | Ergänzt | Finding |
|---|---|---|
| `0003`, `0004` | Geltungsbereiche, Produzenten, Beobachtungen, Regeln und Vollständigkeitsmeldungen der Nutzung | F-01 |
| `0005`, `0006` | Abrechnungsbasis, angehaltene Nutzung, verspätete Nutzung, widersprüchliche Anfragen | F-01 |
| `0007` | geschützte Positionen und Summen endgültiger Rechnungen | F-02, F-03 |
| `0008` | Fingerabdruck der Eingaben eines Entwurfs | F-04 |
| `0009` | Korrekturen, sonst keine überlappenden Zeiträume | F-09 |
| `0010` | eine Sperr-Reihenfolge für alle Schreiber | F-05 |
| `0011` | eingefrorener Nachweis endgültiger Rechnungen | F-06, F-07 |
| `0012` | Herkunft veröffentlichter Preise | F-01 |
| `0013` | Nutzungsquellen und ihre Konten | F-01 |
| `0014` | Datenbankfunktionen für Abrechnungsbasis und Operator-Entscheidungen | F-10 |

```mermaid
erDiagram
  site ||--o{ rack : hat
  rack ||--o{ node : hat
  node ||--o{ gpu : hat
  site ||--o{ meter : "M1"
  rack ||--o{ meter : "M2a, M2, M6"
  node ||--o{ meter : "M3"
  gpu ||--o{ meter : "M4"
  meter ||--o{ meter_reading : "Intervall-kWh + Qualität"
  adapter_instance ||--o{ meter : liest
  gpu ||--o{ gpu_assignment : "gültig von/bis"
  deployment ||--o{ gpu_assignment : läuft
  tenant ||--o{ app : besitzt
  app ||--o{ api_key : nutzt
  api_key ||--o{ usage_interval : "Tokens pro Klasse"
  deployment ||--o{ usage_interval : bedient
  deployment ||--o{ deployment_energy : "pro Stunde"
  tenant ||--o{ tenant_contract : "token / three_part"
  tenant ||--o{ invoice : erhält
  invoice ||--o{ invoice_line : enthält
  rate_card }o--|| deployment : bepreist
  characteristic_def ||--o{ deployment : "beschreibt Attribute"
```

| Gruppe | Tabellen |
|---|---|
| Stammdaten | `site, rack, node, gpu, meter, deployment, gpu_assignment, tenant, app, api_key` |
| Messung | `meter_reading, meter_counter_state, adapter_instance, adapter_status, pue_reading` |
| Nutzung | `request_usage` (pro Anfrage, optional), `usage_interval` (aggregiert, vom Gateway), `billable_usage_interval` (abrechenbar), `usage_hold` (ungeklärt), `usage_source` und `usage_source_account` (wer senden darf), `usage_source_policy`, `usage_coverage`, `usage_change` (verspätet), `usage_request_conflict` |
| Parameter | `parameter, token_weight, power_price, cost_pool, route_policy` |
| Ergebnisse | `deployment_energy, rate_card, invoice, rate_card_source, invoice_line, invoice_evidence, shadow_eval` |
| Erweiterungen | `characteristic_def, tenant_contract, principal, job_run, alert, audit_log` |
| Views | `v_request_eot, v_request_energy, v_kpi_deployment_daily, v_tenant_app_monthly, v_meter_gap_daily, v_router_input_hourly, v_route_mix_daily, v_usage_eot, v_usage_energy, v_billable_usage_eot, v_billable_usage_energy` |

### 4.1 Erweiterbare Merkmale

Modelle und Nicht-KI-Tools unterscheiden sich in vielem: Parameterzahl, Quantisierung,
Kontextlänge, GPU-Typ, Tokens pro Sekunde, Genauigkeit in einem Benchmark, Modelltyp eines
GBDT, Cache-Trefferquote, Kosten pro Aufruf einer externen API. Das sind keine Spalten. Jedes
`deployment` und jede `app` hat ein JSON-Dokument `attributes`, und die Tabelle
`characteristic_def` beschreibt die zulässigen Schlüssel:

| Feld | Bedeutung |
|---|---|
| `key`, `entity` | Name und Tabelle (`deployment` oder `app`) |
| `label_en`, `label_de` | Beschriftung in der Oberfläche |
| `datatype` | number, integer, text, boolean, enum (mit `enum_values`) |
| `unit`, `applies_to_kinds` | Einheit und Arten, für die es gilt (llm, ml, rules, cache, external_api, ...) |
| `required`, `sort_order` | Prüfung und Anzeige |

Die API prüft jeden Schreibzugriff gegen diese Definitionen. Ein neues Merkmal ist eine
Zeile: keine Migration, keine Codeänderung; es erscheint auf der Katalogseite und in den
Exporten.

Die Router-Stufe (`T0` kein Modell, `T1` klassisches ML, `T2` kleines Sprachmodell, `T3`
großes Sprachmodell, `T4` Reasoning und Tools) und die Art (`kind`) sind Felder des
Deployments. Die Router-Views des Artikels (`v_router_input_hourly`, `v_route_mix_daily`)
funktionieren damit für KI- und Nicht-KI-Tools gleichermaßen.

## 5. Mandanten, Rollen und Sicherheit

```mermaid
flowchart LR
  T["Bearer-Token"] -->|"SHA-256-Suche"| P["principal<br/>Rolle, Mandant"]
  P -->|"jede Transaktion:<br/>set_config('ctm.role'),<br/>set_config('ctm.tenant_id')"| DB[("PostgreSQL<br/>Row-Level Security<br/>FORCE RLS")]
```

| Rolle | Geltung | Darf |
|---|---|---|
| operator | global | alles: Stammdaten, Zähler, Adapter, Parameter, Jobs |
| finance | global | Kosten, Preisblätter, Verträge, Rechnungen |
| auditor | global | alles lesen, Audit-Kette prüfen |
| tenant_admin | ein Mandant | eigene Nutzung und Rechnungen lesen; eigene Apps, API-Keys und Routing-Regeln pflegen |
| tenant_viewer | ein Mandant | eigene Nutzung und Rechnungen lesen |
| ingest | global, nur schreibend | Nutzungsdatensätze senden (Gateway) |

- **Mandantentrennung (NFR-05)** erzwingt PostgreSQL mit Row-Level Security auf allen
  Tabellen mit Mandantenbezug, mit `FORCE ROW LEVEL SECURITY`; die Views laufen mit
  `security_invoker`. Ein Fehler in der API kann keine Zeilen eines anderen Mandanten
  preisgeben. Die Datenbankrolle der Anwendung darf **kein** Superuser sein (Superuser
  umgehen RLS); die Readiness-Prüfung warnt in diesem Fall.
- **Datenbankkonten (F-10)**: Das Eigentümerkonto `ctm` nutzen nur Migration und Seed. API, Worker und
  Collector verbinden sich als `ctm_api`, `ctm_worker` und `ctm_collector`. Ihnen gehören keine Tabellen,
  deshalb können sie weder Trigger noch Row-Level Security abschalten. Ihre Rechte stehen in
  `src/ctm/accounts.py`, und `ctm migrate` setzt sie. Datenbankfunktionen schreiben die Abrechnungsbasis
  und prüfen bei Entscheidungen das Token eines Operators. Docker Compose nutzt die Konten immer, Helm mit
  `database.separateAccounts=true` ([operations.md](operations.md), Abschnitt 3.5).
- **Audit (NFR-06)**: Trigger schreiben jedes Einfügen, Ändern und Löschen von Stammdaten,
  Parametern, Verträgen, Rechnungen und Konten in `audit_log`, dazu jeden Joblauf. Jeder
  Eintrag enthält den SHA-256 des vorherigen. `GET /api/v1/audit/verify` rechnet die Kette
  nach. Das Log ist nur anfügbar (Ändern und Löschen blockiert ein Trigger).
- **Tokens** werden nur als SHA-256 gespeichert. Anlegen mit `ctm create-principal`.
- **Telemetrie (NFR-04)**: Collectors brauchen nur lesende Konten auf den Zählern und sollten
  nur im Out-of-Band-Netz laufen. Das Helm-Chart begrenzt ihren ausgehenden Verkehr per
  NetworkPolicy.

## 6. Hochverfügbarkeit

```mermaid
flowchart TB
  LB["Ingress / Load Balancer"] --> A1["API-Pod 1"] & A2["API-Pod 2"] & A3["API-Pod 3"]
  A1 & A2 & A3 --> PB["PgBouncer-Pooler x2<br/>(Transaktionsmodus)"]
  PB --> PRI[("Primary")]
  W1["Worker 1 (Leader)"] --> PRI
  W2["Worker 2 (Standby)"] -.-> PRI
  C1["Collector 1<br/>Leases Adapter a, c"] --> PRI
  C2["Collector 2<br/>Leases Adapter b, d"] --> PRI
  PRI == "synchron<br/>(ANY 1)" ==> R1[("Replikat 1")]
  PRI == "synchron" ==> R2[("Replikat 2")]
  subgraph Zones["verteilt über Zonen und Knoten"]
    A1
    A2
    A3
  end
```

| Komponente | Wie sie einen Ausfall übersteht |
|---|---|
| API | zustandslos, 3 Replikate über Zonen, PodDisruptionBudget `minAvailable: 2`, Readiness-Prüfung auf Datenbank und Schema-Version |
| Worker | alle Replikate laufen; nur der Inhaber eines PostgreSQL-Advisory-Locks arbeitet. Der Lock hängt an der Session: Stirbt der Pod oder seine Verbindung, wird der Lock frei und der andere Worker übernimmt innerhalb eines Intervalls. Alle Jobs sind idempotent (neu berechnen und ersetzen). |
| Collector | jede Adapter-Instanz wird über einen Session-Advisory-Lock von genau einem Collector gehalten. Collectors ohne Lease versuchen bei jedem Takt, freie zu übernehmen. Failover getestet: etwa 20 Sekunden. Der Zählerstand liegt in der Datenbank; keine Energie geht verloren oder wird doppelt gezählt. |
| Datenbank | CloudNativePG-Cluster mit 3 Instanzen, synchrone Replikation `ANY 1` mit `dataDurability: required`: Ein Commit wird erst bestätigt, wenn ein Replikat ihn hat. Automatisches Failover, Switchover bei Updates. Backups als Volume-Snapshots oder mit dem Barman-Cloud-Plugin in Object Storage, mit Point-in-Time-Recovery. |
| Zähler | ein nicht lesbarer Zähler führt zu `gap_filled`-Intervallen und einem Abdeckungsalarm, nie zu stillschweigend fehlender Energie. |

Verbindungen: Die API geht über PgBouncer im Transaktionsmodus (Prepared Statements sind mit
`CTM_DB_DISABLE_PREPARE=true` abgeschaltet). Collectors, Worker und Migrationen brauchen
Session-Funktionen (Advisory Locks) und verbinden sich direkt mit dem Primary-Service (`-rw`).

## 7. Software-Lifecycle und Updates ohne Unterbrechung

```mermaid
flowchart LR
  PR["Pull Request"] --> CI["CI: ruff, pytest mit PostgreSQL,<br/>Image-Build, helm lint"]
  CI --> TAG["Tag vX.Y.Z"]
  TAG --> REL["Release: Image nach GHCR,<br/>Helm-Chart-Paket"]
  REL --> STG["helm upgrade auf Staging"]
  STG --> PROD["helm upgrade auf Produktion"]
  PROD -->|"Problem"| RB["helm rollback<br/>(Schema bleibt kompatibel)"]
```

- **Versionen**: Semantic Versioning. Der Image-Tag entspricht der `appVersion` des Charts.
- **Migrationen**: nur vorwärts, nummerierte SQL-Dateien, eingespielt von `ctm migrate` unter
  einem Advisory Lock, mit Prüfsumme in `schema_migrations` vermerkt. Wurde eine Datei nach
  dem Einspielen geändert oder fehlt sie, bricht `ctm migrate` ab: eingespielte Migrationen nie
  ändern, sondern eine neue hinzufügen.
- **Expand and Contract**: Ein Release darf nur *hinzufügen* (Tabellen, nullbare Spalten,
  Views). Code der Version N muss auf Schema N+1 laufen. Alte Spalten werden ein Release
  später entfernt, wenn kein laufender Code sie mehr nutzt. Das macht Rolling Update und
  Rollback sicher.
- **Ablauf eines Upgrades** (Helm): Der Migrations-Job läuft als `pre-upgrade`-Hook. Nur wenn
  er erfolgreich ist, werden die Deployments aktualisiert, ein Pod nach dem anderen
  (`maxSurge: 1`, `maxUnavailable: 0`). Ein neuer API-Pod bekommt erst Verkehr, wenn
  `/healthz/ready` grün ist; dafür braucht er die Datenbank und mindestens die Schema-Version,
  die dieser Code verlangt (`SCHEMA_VERSION_REQUIRED`). Alte Pods warten im `preStop`, bis der
  Load Balancer sie entfernt hat.
- **Datenbank-Updates**: CloudNativePG aktualisiert zuerst die Replikate und schaltet dann den
  Primary um (`primaryUpdateMethod: switchover`): wenige Sekunden Reconnects, kein Datenverlust.
- **Rollback**: `helm rollback` kehrt zum vorherigen Image zurück. Das Schema bleibt; dank
  Expand and Contract ist das sicher.

Details und Befehle: [operations.md](operations.md).

## 8. Beobachtbarkeit

| Endpunkt | Inhalt |
|---|---|
| `/healthz/live` | Prozess lebt |
| `/healthz/ready` | Datenbank erreichbar, Schema-Version ausreichend, Warnungen (z. B. Superuser-Rolle) |
| `/metrics` (API, Port 8080) | Prometheus: API-Latenz pro Route, angenommene Nutzungszeilen |
| `:9100/metrics` (Collector, Worker) | Samples und Fehler pro Adapter, Worker-Läufe pro Job und Status, `ctm_worker_is_leader` |
| Tabelle `adapter_status` und Seite *Zähler & Adapter* | letzter Lesevorgang, letzter Fehler, Inhaber-Instanz pro Adapter |
| Tabelle `job_run` | jeder Worker-Job mit Dauer und Ergebnis |
| Tabelle `alert` und Dashboard | Messlücke, Abdeckung, PUE-Plausibilität, angehaltene Nutzung, verspätete Nutzung, veraltetes Preisblatt |
| `GET /api/v1/audit/verify` | Audit-Kette, Nachweise endgültiger Rechnungen, Rechte des Datenbankkontos |

## 9. Nachverfolgung der Anforderungen

| ID | Stand in 0.2.0 |
|---|---|
| FR-01 Stammdaten mit Beziehungen und Gültigkeit | erledigt (Registry-API, `valid_from/valid_to` an Zählern und Zuweisungen; DCIM/CMDB-Import über die API) |
| FR-02 SNMP, Modbus, OPC UA, Redfish, DCGM, Gateway, OTel | erledigt außer OPC UA (als Adapter-Plugin ergänzbar) |
| FR-03 Qualitätskennzeichen pro Intervall | erledigt |
| FR-04 Messlücke pro Rack und gegen den Facility-Zähler, Alarme | erledigt |
| FR-05 Versionierte Parameter, nie überschrieben | erledigt |
| FR-06 Stündliche Zuordnung pro Deployment, Tool, Key, Mandant, reproduzierbar | erledigt |
| FR-07 Kalibrierläufe | offen (Roadmap) |
| FR-08 Preisblätter, dreiteiliger Tarif | erledigt |
| FR-09 Rechnungen, ERP-Export, Rückverfolgbarkeit | erledigt (CSV) |
| FR-10 Mandantensicht | erledigt (Web-UI, API, CSV) |
| FR-11 Betriebs-KPIs | erledigt (Dashboard) |
| FR-12 CO2e | teilweise (Info-Spalte pro Rechnungsposition aus einem Emissionsfaktor-Parameter) |
| NFR-01 Zugeordnet = gemessene Rack-Energie | erledigt, durch Tests abgedeckt |
| NFR-02 Uhren, Intervalle in UTC | UTC-Intervalle erledigt; Zeitsynchronisation ist Betriebsaufgabe (NTP/PTP) |
| NFR-03 99,5 % gemessen | Abdeckungsbericht und Alarm |
| NFR-04 Out-of-Band, nur lesend, keine Inhalte | keine Inhalte gespeichert; Netz und Konten: Betrieb (NetworkPolicy im Chart) |
| NFR-05 Mandantentrennung | erledigt (Row-Level Security) |
| NFR-06 Unveränderliches Log | erledigt (Hash-Kette, Prüfung) |
| NFR-07 Aufbewahrung | offen (noch keine automatische Aufbewahrung) |
| NFR-08 100 Racks, 10 Mio. Anfragen/Tag, Tagespartitionen | offen (noch keine Partitionierung; aggregierte Nutzung hält die Mengen klein) |
