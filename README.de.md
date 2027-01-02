# Cost per Token Meter

**Was kostet ein Token wirklich?** Diese Draft-Anwendung beantwortet die Frage für ein
KI-Rechenzentrum: Sie liest die Energiezähler vom Gebäudeanschluss bis zur GPU (M1 bis M6),
zählt die Tokens pro Tool, verteilt Energie und Vollkosten stündlich, bepreist sie und
erstellt nachvollziehbare Rechnungen pro Mandant.

Sie ist die Begleitanwendung zur Special Edition *„What Does a Token Really Cost?“* der
Artikelserie *AI Infrastructure and Request Processing* von Antonius Klein. Sie verwendet
das PostgreSQL-Schema des Artikels (v1.3) sowie Logik, Import und Export des
Begleit-Workbooks (v1.5).

<!-- Hier den LinkedIn-Link einfügen, zum Beispiel:
     Autor: [Antonius Klein](https://www.linkedin.com/in/...) -->

[English version](README.md)

![Dashboard](docs/images/de-dashboard.png)

> **Entwurf, ohne Gewähr.** MIT-Lizenz. Kein eichrechtlich zugelassenes Messsystem.
> Lies [DISCLAIMER.md](DISCLAIMER.md), bevor du eine Zahl auf eine Rechnung schreibst.

## Was sie kann

| Bereich | Was du bekommst |
|---|---|
| Zähler M1 bis M6 | Steckbare Adapter: Redfish (BMC, PDU, Power Shelf), NVIDIA DCGM Exporter, Modbus TCP (Hauptverteilung, Abgangskasten, Wärmemengenzähler), SNMP v2c (PDU), eingebauter Simulator. Ein eigener Adapter sind etwa 30 Zeilen Python. |
| Tokens | Push-API für das Gateway und Abbildung von OpenTelemetry `gen_ai.usage.*`. Token-Klassen Input, Cache Write, Cache Read, Output, Reasoning, gewichtet zu Output-Äquivalent-Tokens (EOT). |
| Zuordnung | Stündlich pro Rack, Deployment, Tool (App), API-Key und Mandant. Die zugeordnete IT-Energie jeder Stunde ist gleich der gemessenen Rack-Energie (NFR-01). Facility-Energie über gemessene oder parametrierte PUE. |
| Kosten und Preis | Vollkostenstapel (Abschreibung, Facility, Strom, Leistungspreis, Betrieb), J und $ pro nützlichem EOT, Preisblatt mit Marge. |
| Abrechnung | Token-Tarif oder dreiteiliger Tarif (Kapazität, Nutzung, Energiepreis-Anpassung). Entwurf, Festschreiben (unveränderlich, mit eingefrorenem Nachweis), Korrektur einer endgültigen Rechnung, Rückverfolgung jeder Position bis zu Messwerten und Nutzung, CSV-Export fürs ERP. |
| Schutz der Abrechnung | Nutzung zählt einmal. Neue Quellen und überlappende Meldungen werden angehalten, bis ein Operator entscheidet. Veraltete Entwürfe, falsche Summen und überlappende Zeiträume weist die Datenbank selbst ab. |
| Datenqualität | Qualitätskennzeichen pro Intervall (gemessen, geschätzt, Lücke gefüllt), Messlücke pro Rack, Abdeckung, PUE-Plausibilität, Alarme. |
| Router | Stufen T0 (kein Modell) bis T4 (großes Reasoning-Modell), Routing-Regeln, Mix und Kosten pro Stufe: die Eingangsdaten eines kostenbewussten Routers. |
| Erweiterbar | Merkmale von Modellen und Nicht-KI-Tools (GBDT, Regeln, Cache, ...) sind Daten, kein Code: beliebige Attribute im Katalog ergänzen. |
| Mandanten | Row-Level Security in PostgreSQL. Jeder Mandant sieht nur seine eigene Nutzung, Rechnungen und Apps. |
| Datenbankkonten | API, Worker und Collector haben je ein eigenes Konto, und keinem davon gehören die Tabellen (mit Docker Compose automatisch, mit Helm eine Einstellung). |
| Audit | Hash-verkettetes, nur anfügbares Audit-Log jeder Änderung und jeder Neuberechnung, mit Prüffunktion. |
| Workbook | Beispieltag des Workbooks importieren, in die Workbook-Vorlage exportieren (Excel rechnet die Formeln neu) oder als flache Datei. |
| Betrieb | Ein Container-Image, zustandslose API, Worker mit Leader-Wahl, Collectors mit Leases, Helm-Chart mit PostgreSQL-HA (CloudNativePG), Rolling Updates ohne Unterbrechung. |
| Sprachen | Web-Oberfläche und Dokumentation auf Englisch und Deutsch. |

## Schnellstart (lokal, 5 Minuten)

Du brauchst Docker mit Docker Compose v2 ([Voraussetzungen](docs/de/prerequisites.md)).

```bash
git clone https://github.com/Yonathan1963/Cost_per_Token_Meter_Public.git
cd Cost_per_Token_Meter_Public
docker compose up --build
```

### Demo-Zugangsdaten

Öffne <http://localhost:8080> und melde dich mit einem der Demo-Tokens an:

| Token | Rolle | Sieht |
|---|---|---|
| `demo-operator-token` | operator | alles, darf alles ändern |
| `demo-finance-token` | finance | Kosten, Preise, Rechnungen |
| `demo-auditor-token` | auditor | alles, nur lesend |
| `demo-engineering-token` | Mandanten-Admin von *engineering* | nur eigene Nutzung und Rechnungen |
| `demo-cs-token` | Mandanten-Leser von *customer-service* | nur eigene Nutzung und Rechnungen |

> **[KI-001 – Anmeldung in Microsoft Edge](docs/de/known-issues.md)**
> Falls die Token-Eingabe im bestehenden Edge-Profil scheitert, öffne die Demo in Firefox, in Edge InPrivate oder in einem neuen Edge-Profil ohne Microsoft-Anmeldung.

### Was beim Start passiert

Der Stack startet PostgreSQL, führt die Migrationen aus, lädt das Beispiel-Rack des Artikels
mit zwei Tagen Historie und startet die API mit Web-Oberfläche, den Worker, zwei
Collector-Replikate und einen Geräte-Simulator, der Redfish, DCGM, Modbus TCP und SNMP wie
echte Zähler spricht. Nach etwa einer Minute zeigt das Dashboard rund 2,0 J pro nützlichem
EOT für das große Modell und 0,4 J für das kleine, wie im Artikel.

Beenden mit `docker compose down` (mit `-v` werden die Daten gelöscht). Wie du eine bestehende Installation
aktualisierst, steht in [Abschnitt 4.6 der Betriebsanleitung](docs/de/operations.md#46-eine-docker-compose-installation-aktualisieren).

Die Demo-Tokens sind öffentlich. Der Port ist nur an `localhost` gebunden. Den Demo-Modus
nie in einem Netzwerk betreiben.

## Dokumentation

| Dokument | Deutsch | English |
|---|---|---|
| Voraussetzungen | [docs/de/prerequisites.md](docs/de/prerequisites.md) | [docs/en/prerequisites.md](docs/en/prerequisites.md) |
| Benutzerhandbuch | [docs/de/user-guide.md](docs/de/user-guide.md) | [docs/en/user-guide.md](docs/en/user-guide.md) |
| Architektur | [docs/de/architecture.md](docs/de/architecture.md) | [docs/en/architecture.md](docs/en/architecture.md) |
| Zähler M1 bis M6 anbinden | [docs/de/adapters.md](docs/de/adapters.md) | [docs/en/adapters.md](docs/en/adapters.md) |
| Betrieb, HA und Lifecycle | [docs/de/operations.md](docs/de/operations.md) | [docs/en/operations.md](docs/en/operations.md) |
| Architekturentscheidungen (Englisch) | [docs/remediation/decisions](docs/remediation/decisions/README.md) | |
| Regressionsberichte (Englisch) | [docs/remediation/regression](docs/remediation/regression/README.md) | |
| Bekannte Probleme | [docs/de/known-issues.md](docs/de/known-issues.md) | [docs/en/known-issues.md](docs/en/known-issues.md) |

Die REST-API dokumentiert sich selbst unter <http://localhost:8080/docs> (OpenAPI).

## Technische Validierung und Laborergebnisse

Die technische Validierung des Cost per Token Meter umfasst sieben
Testserien mit 31 definierten Prüfzielen. Untersucht wurden
PostgreSQL-Replikation, Hochverfügbarkeit, automatisches Failover,
Schreibverhalten bei Systemausfällen, parallele Verarbeitung und
Abrechnungsintegrität.

| Testserie | Untersuchungsgegenstand | PASS | FAIL | PARTIAL |
|---|---|---:|---:|---:|
| [HA-01](docs/validation/HA-01/README.md) | Replikataustausch und Speicherpersistenz | 1 | 0 | 0 |
| [HA-02](docs/validation/HA-02/README.md) | Kontrollierter Primary-Wechsel | 1 | 0 | 0 |
| [HA-03](docs/validation/HA-03/README.md) | Marker-Wiederherstellung und automatisches Failover | 2 | 0 | 0 |
| [HA-04](docs/validation/HA-04/README.md) | Ausfall eines Kubernetes-Workers | 1 | 0 | 0 |
| [HA-05](docs/validation/HA-05/README.md) | Schreibverhalten bei Systemausfällen | 5 | 0 | 0 |
| [HA-06](docs/validation/HA-06/README.md) | Operator- und Datenbankverfügbarkeit | 6 | 1 | 0 |
| [HA-07](docs/validation/HA-07/history/README.md) | Rechnungs- und Abrechnungsintegrität | 6 | 7 | 1 |
| **Gesamt** | **31 Prüfziele** | **22** | **8** | **1** |

Die Labordokumentation umfasst Originalskripte, beobachtete
Testergebnisse, Fehleranalysen und SHA256-Prüfsummen.

Aus den Tests und den Prüfungen danach entstanden zehn dokumentierte Findings. Alle zehn sind in der
Anwendung behoben: F-01 ist geschlossen, F-02 bis F-10 sind in einem Docker-Desktop-Cluster
verifiziert. Die Tabelle zeigt die ursprünglichen Ergebnisse und bleibt unverändert. Die
wiederholten Tests stehen in den [Regressionsberichten](docs/remediation/regression/README.md).

- [Validierungsübersicht](docs/validation/README.md)
- [Vollständige Testmatrix](docs/validation/TEST-MATRIX.md)
- [Findings und Stand der Gegenmaßnahmen](docs/validation/findings/FINDINGS.md)
- [Testumgebung und Hardware](docs/validation/test-environment/TEST-ENVIRONMENT.md)
- [Systemanforderungen und Betriebsprofile](docs/validation/REQUIREMENTS.md)
- [Gesamtabgleich der Rechnungsintegrität](docs/validation/HA-07/HA-07.1z61/README.md)

**Geltungsbereich und Einschränkungen.** Die Ergebnisse beziehen sich
auf die dokumentierte Laborumgebung und die jeweiligen Testbedingungen.
Mehrere Versuche reproduzieren gezielt Fehler. Alle Clusterknoten liefen auf
einem Rechner, mit synthetischen Daten. Die Ergebnisse stellen keine Produktionsfreigabe dar.
Sie begründen weder allgemeine Verfügbarkeitsgarantien noch eine
Garantie für eine verlustfreie Wiederherstellung.

## Aufbau des Repositorys

```
src/ctm/            Python-Paket (API, Rechenkern, Adapter, Simulator, Workbook-I/O)
src/ctm/static/     Web-Oberfläche (reines JavaScript, kein Build-Schritt)
db/migrations/      0001 = Schema v1.3 des Artikels, 0002+ = Anwendung
db/init/            lokale Datenbankrollen (kein Superuser, damit Row-Level Security greift)
db/accounts/        ein Datenbankkonto pro Dienst für Docker Compose
deploy/helm/        Helm-Chart für Kubernetes (HA)
deploy/cnpg-operator/  Werte und Patch für den PostgreSQL-Operator
deploy/lab/         Testinstallation und Prüfprogramm für Docker Desktop
workbook-template/  Begleit-Workbook v1.5 für Import und Export
tests/              Unit- und Integrationstests (pytest, PostgreSQL)
docs/               Dokumentation auf Englisch und Deutsch
```

## Entwicklung

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
docker run -d --name ctm-pg -e POSTGRES_PASSWORD=postgres -p 5432:5432 \
  -v "$PWD/db/init:/docker-entrypoint-initdb.d:ro" postgres:16-alpine
export CTM_DATABASE_URL=postgresql://ctm:ctm@localhost:5432/ctm
ctm migrate && ctm seed --demo --backfill-days 1
ctm api &  ctm worker &  ctm collector &
CTM_TEST_DATABASE_URL=$CTM_DATABASE_URL pytest   # mit den Konten aus db/accounts/create.sh (Passwort = Name) auch F-10
ruff check src tests
```

## Stand

Version 0.2.0 ist ein **Entwurf**. Getestet: Unit- und Integrationstests gegen PostgreSQL 16
(der Beispieltag des Workbooks ergibt die Ergebnisse des Workbooks), der komplette Docker
Compose Stack einschließlich Collector-Failover und dem Update von 0.1.0 sowie das Helm-Chart in einem
Docker-Desktop-Cluster mit drei Workern und drei PostgreSQL-Instanzen
([Bericht](docs/remediation/regression/CLUSTER-CHECK-REPORT.md)). Noch nicht getestet: ein produktiver
Cluster, Dauerlast, ein Knotenausfall, während die Anwendung rechnet, und echte Zähler (die
Protokoll-Adapter wurden nur gegen den eingebauten Simulator getestet). Noch nicht umgesetzt:
OPC-UA-Adapter, Kalibrierläufe der Token-Gewichte (Anhang C des Artikels), Partitionierung
und automatische Aufbewahrungsfristen. Siehe [CHANGELOG.md](CHANGELOG.md).

Der Entwicklungsverlauf liegt in einem privaten Repository. Commit-Hashes, Nummern von Pull Requests und
CI-Läufe in den Berichten beziehen sich darauf, deshalb öffnen sich einige dieser Links hier nicht.

## Lizenz

[MIT](LICENSE) © 2026 Antonius Klein. Bereitgestellt „wie besehen“, ohne jede Gewährleistung.
Deutsche Übersetzung (unverbindlich): [LICENSE.de.md](LICENSE.de.md).
