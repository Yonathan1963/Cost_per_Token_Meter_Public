# Betrieb: Hochverfügbarkeit und Software-Lifecycle

[English](../en/operations.md) · [README](../../README.de.md)

Werden die Zahlen dieser Anwendung zur Grundlage von Rechnungen, muss sie wie ein
Abrechnungssystem laufen: keine verlorenen Messwerte, keine Doppelzählung, Updates ohne
Unterbrechung und jede Änderung nachvollziehbar. Dieses Dokument beschreibt Installation,
Update, Sicherung und Betrieb auf Kubernetes. Das Design steht in
[architecture.md](architecture.md), Abschnitte 6 und 7.

> Das Helm-Chart lief mit getrennten Datenbankkonten in einem Docker-Desktop-Cluster mit drei Workern
> ([Bericht](../remediation/regression/CLUSTER-CHECK-REPORT.md)). Auf einem produktiven Cluster lief es
> noch nicht. Erst auf einem Staging-Cluster testen, zum Beispiel mit [deploy/lab](../../deploy/lab/README.md).

## 1. Zielbild

| Komponente | Replikate | Verteilung | Disruption Budget |
|---|---|---|---|
| API und Web-UI | 3 (optional HPA 3 bis 10) | Zonen und Knoten | mindestens 2 verfügbar |
| Worker | 2 (ein Leader) | Zonen und Knoten | höchstens 1 nicht verfügbar |
| Collector | 2 oder mehr | Zonen und Knoten | höchstens 1 nicht verfügbar |
| PostgreSQL (CloudNativePG) | 3 Instanzen, synchron `ANY 1` | Anti-Affinity pro Knoten | verwaltet der Operator |
| PgBouncer-Pooler | 2 | | |

## 2. Image bauen und veröffentlichen

Der Workflow `.github/workflows/release.yml` baut das Image bei einem Tag `v*`, schiebt es in
die GitHub Container Registry und hängt das gepackte Helm-Chart an das GitHub-Release. Von Hand:

```bash
docker build -t ghcr.io/<owner>/cost-per-token-meter:0.2.0 .
docker push ghcr.io/<owner>/cost-per-token-meter:0.2.0
```

Das Paket in GitHub öffentlich machen (Packages, Package settings) oder im Chart
`imagePullSecrets` setzen.

## 3. Installation

### 3.1 CloudNativePG-Operator (einmal pro Cluster)

```bash
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm upgrade --install cnpg cnpg/cloudnative-pg --namespace cnpg-system --create-namespace \
  --version 0.30.0 -f deploy/cnpg-operator/values.yaml
kubectl -n cnpg-system patch deployment cnpg-cloudnative-pg \
  --patch-file deploy/cnpg-operator/wait-for-api.yaml
kubectl -n cnpg-system rollout status deployment cnpg-cloudnative-pg
```

Die Werte starten drei Operatoren auf verschiedenen Knoten, damit bei einem Ausfall ein anderer
übernimmt. Der Patch ergänzt einen Init-Container, der wartet, bis die Kubernetes-API antwortet.
Ohne ihn beendet sich der Operator, wenn ein zurückkehrender Knoten noch kein Netz hat, und
Kubernetes startet ihn mit wachsenden Pausen neu. Den Patch nach einer Neuinstallation des
Operators erneut ausführen; bei `helm upgrade` bleibt er erhalten.

- Ein Pod im Status `Init:0/1` wartet auf die API. Den Grund zeigt
  `kubectl -n cnpg-system logs <pod> -c wait-for-api`.
- Der Init-Container nutzt das öffentliche Image `python:3.12-slim`. Bei einer internen Registry
  das Image in der Datei ändern.

Eine Operator-Version verwenden, die den Abschnitt `synchronous` mit `dataDurability`
unterstützt (1.26 oder neuer). Das aktuelle Release steht in der
[CloudNativePG-Dokumentation](https://cloudnative-pg.io/documentation/).

### 3.2 Die Anwendung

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

Was passiert:

1. Helm legt den PostgreSQL-Cluster an (`ctm-pg`, Datenbank `ctm`, Eigentümer `ctm`, kein
   Superuser), den PgBouncer-Pooler, die Deployments, Services, PodDisruptionBudgets und
   NetworkPolicies.
2. Der Migrations-Job (`post-install`-Hook) wartet auf die Datenbank, spielt das Schema ein
   und ergänzt Standard-Parameter und Merkmale. Er legt keine Zugänge an.
3. Die API-Pods werden bereit, sobald das Schema vorhanden ist. Gibt es keinen aktiven
   Operator, legen sie ihn innerhalb weniger Sekunden aus dem Bootstrap-Token an.

Mit dem Bootstrap-Token anmelden und persönliche Zugänge anlegen; für die tägliche Arbeit
braucht man das Bootstrap-Token danach nicht mehr:

```bash
kubectl -n metering exec deploy/ctm-api -- ctm create-principal alice operator
kubectl -n metering exec deploy/ctm-api -- ctm create-principal gateway-prod ingest
kubectl -n metering exec deploy/ctm-api -- ctm create-principal acme-viewer tenant_viewer --tenant acme
```

Jeder Befehl gibt das neue Token einmal aus.

### 3.3 Externes PostgreSQL statt CloudNativePG

```bash
kubectl -n metering create secret generic ctm-db --from-literal=url='postgresql://ctm:...@pg.example:5432/ctm?sslmode=require'
helm upgrade --install ctm deploy/helm/cost-per-token-meter -n metering \
  --set database.mode=external --set database.external.existingSecret=ctm-db ...
```

Die Rolle in der URL muss Eigentümerin der Datenbank sein, darf aber kein Superuser sein
(Row-Level Security). Soll die API über einen Pooler im Transaktionsmodus gehen, dessen URL in
`database.external.poolerSecret` angeben; Collectors, Worker und Migrationen nutzen immer die
direkte URL, weil sie Session-Advisory-Locks brauchen.

### 3.4 Demo auf Kubernetes

`--set demo.enabled=true` lädt das Beispiel-Rack, startet den Geräte-Simulator und legt die
öffentlichen Demo-Zugänge an. Nur für Testcluster.

### 3.5 Ein Datenbankkonto pro Dienst

Das Konto `ctm` besitzt die Tabellen, und ein Besitzer kann die Regeln abschalten, die
festgeschriebene Rechnungen und das Audit-Log schützen. Mit `database.separateAccounts=true` nutzt
es nur noch der Migrations-Job (und der Demo-Seed). Die anderen Pods nutzen:

| Konto | Genutzt von | Kann nicht |
| --- | --- | --- |
| `ctm_api` | API | Tabellen oder Regeln ändern, Audit-Log oder eingefrorene Nachweise bearbeiten, die Abrechnungsbasis schreiben, Token-Hashes lesen |
| `ctm_worker` | Worker | dasselbe, außerdem Rechnungen, Preise oder Quellen schreiben, Token-Hashes oder Audit-Einträge lesen |
| `ctm_collector` | Collectors | dasselbe, außerdem Nutzung, Rechnungen oder Zugänge lesen |

`ctm migrate` setzt die Rechte dieser Konten bei jedem Lauf und entfernt alle anderen.

API und Worker bauen die Abrechnungsbasis über Datenbankfunktionen auf (Migration `0014`). Diese
prüfen jedes Zeitfenster gegen die gespeicherten Nachweise. Entscheidungen eines Operators, etwa eine
Quelle bestätigen oder einen Zugang anlegen, brauchen dort zusätzlich das Token eines aktiven Operators.

Waren die getrennten Konten schon vor Migration `0014` eingeschaltet, antworten die alten API-Pods ab
der Migration mit einem Fehler, bis sie ersetzt sind, meist etwa eine Minute. Gateways müssen ihre
Aufrufe wiederholen.

**Neue Installation:** den Befehl in 3.2 um `--set database.separateAccounts=true` ergänzen.

**Bestehende Installation mit CloudNativePG:** zweimal aktualisieren.

```bash
# 1. legt die Konten und ihre Secrets an, sonst ändert sich nichts
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set image.tag=<neu>
kubectl -n metering get cluster ctm-pg -o jsonpath='{.status.managedRolesStatus.byStatus.reconciled}'
#    warten, bis dort ctm_api, ctm_worker und ctm_collector stehen

# 2. stellt die Dienste um
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set database.separateAccounts=true
```

Beginnst du mit Schritt 2, bricht der Migrations-Job mit *database accounts are missing* ab, und die
laufenden Pods bleiben, wie sie sind.

**Externes PostgreSQL:** Ein Administrator legt die drei Konten einmal an. Danach ihre URLs in
Secrets mit dem Schlüssel `url` ablegen und diese in `database.external.apiSecret`, `workerSecret`
und `collectorSecret` angeben. `apiSecret` darf auf den Pooler zeigen.

```sql
CREATE ROLE ctm_api       LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE ctm_worker    LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE ctm_collector LOGIN PASSWORD '...' NOSUPERUSER NOCREATEDB NOCREATEROLE;
```

Teilen sich mehrere Installationen einen PostgreSQL-Server, bekommt jede mit
`CTM_DB_ACCOUNT_PREFIX` eigene Namen (`extraEnv`, nur mit externer Datenbank).

**Prüfen:** `GET /api/v1/audit/verify` liefert `"database_account": null`. Sonst nennt es das
Problem, und jeder Dienst schreibt es beim Start in sein Log.

**Zurück:** `--set database.separateAccounts=false` führt zu einem Konto zurück. Daten ändern sich nicht.

**Docker Compose** erledigt das alles selbst, auch bei einer bestehenden Datenbank. Hast du
`POSTGRES_PASSWORD` nach dem Anlegen der Datenbank geändert, setze zuerst den alten Wert wieder ein.

## 4. Updates ohne Unterbrechung

### 4.1 Ablauf

```bash
helm upgrade ctm deploy/helm/cost-per-token-meter -n metering --reuse-values --set image.tag=0.2.0
kubectl -n metering rollout status deploy/ctm-api
```

1. **Zuerst die Migration.** Der `pre-upgrade`-Hook führt `ctm migrate` mit dem *neuen* Image
   aus. Schlägt sie fehl, bricht Helm ab und sonst ändert sich nichts.
2. **Rolling Update.** Jedes Deployment ersetzt einen Pod nach dem anderen (`maxSurge: 1`,
   `maxUnavailable: 0`). Ein neuer API-Pod bekommt erst Verkehr, wenn `/healthz/ready` grün ist.
   Ein alter Pod wartet 10 Sekunden im `preStop`, damit der Load Balancer keine Anfragen mehr
   schickt, und beendet dann seine offenen Anfragen.
3. **Worker und Collectors** geben bei `SIGTERM` ihre Advisory Locks frei. Das andere
   Replikat übernimmt die Leader-Rolle oder die Adapter-Leases innerhalb eines Takts. Messwerte
   gehen nicht verloren: Der neue Besitzer macht beim in der Datenbank gespeicherten
   Zählerstand weiter, und die Stunde wird neu berechnet.

### 4.2 Regeln für jedes Release (Expand and Contract)

| Erlaubt in Release N | Nicht erlaubt in Release N |
|---|---|
| neue Tabelle, neue View | Tabelle, Spalte oder View löschen oder umbenennen, die Release N−1 nutzt |
| neue nullbare Spalte oder Spalte mit Default | bestehende Spalte ohne Default auf `NOT NULL` setzen |
| neuer Index (`CREATE INDEX CONCURRENTLY` in eigener Migration) | Bedeutung einer bestehenden Spalte ändern |
| neuer Parameter-Schlüssel mit Default | Parameter-Schlüssel entfernen, den alter Code liest |

Etwas entfernen: in Release N nicht mehr verwenden, in Release N+1 entfernen.
`SCHEMA_VERSION_REQUIRED` in `src/ctm/__init__.py` nur erhöhen, wenn der Code das neue Schema
wirklich braucht. Eine bereits eingespielte Migration nie ändern, sondern eine neue Datei
anlegen.

### 4.3 Rollback

```bash
helm history ctm -n metering
helm rollback ctm <revision> -n metering
```

Das Schema bleibt auf der neueren Version; der alte Code verträgt das wegen der obigen Regeln.
Ergebnisse sind neu berechenbar: Nach einem Rollback die betroffenen Stunden mit
`ctm allocate --start ... --end ...` neu rechnen.

### 4.4 PostgreSQL-Updates

- **Minor-Versionen und Operator-Updates**: CloudNativePG aktualisiert zuerst die Replikate und
  schaltet dann den Primary um (`primaryUpdateMethod: switchover`). Clients verbinden sich
  innerhalb von Sekunden neu. Readiness-Prüfung der API und Wiederholung der Collectors
  überbrücken die kurze Lücke.
- **Major-Versionen** (z. B. 16 auf 17): planen. CloudNativePG unterstützt ein In-place-Major-
  Upgrade (mit Unterbrechung) und den Import eines laufenden Clusters in einen neuen. Auf einer
  Kopie testen, siehe CloudNativePG-Dokumentation.

### 4.5 Kubernetes-Wartung

`kubectl drain` beachtet die PodDisruptionBudgets: Mindestens zwei API-Pods bleiben aktiv,
und höchstens ein Worker und ein Collector werden gleichzeitig verschoben.

### 4.6 Eine Docker-Compose-Installation aktualisieren

Führe diese Befehle im Ordner des Repositorys aus. Die Daten bleiben im Volume `pgdata`.

```bash
docker compose exec -T db pg_dump -U postgres -Fc ctm > ../ctm-backup.dump   # 1. Sicherung
git pull                                                                    # 2. neue Version
docker compose up -d --build                                                # 3. aktualisieren und neu starten
curl http://127.0.0.1:8080/healthz/ready                                    # 4. Status, Schema und Version
```

In der Windows PowerShell beschädigt `>` eine Binärdatei. Nimm für Schritt 1 diesen Befehl:

```powershell
cmd /c "docker compose exec -T db pg_dump -U postgres -Fc ctm > ..\ctm-backup.dump"
```

Die Dienste `accounts`, `migrate` und `seed` enden mit *Exited*; das ist richtig. Nach einem Update von einer
Version vor Migration `0011` müssen Entwürfe neu erstellt werden. Ältere endgültige Rechnungen bleiben gültig,
haben aber keinen eingefrorenen Nachweis. Das Update von 0.1.0 ist
[getestet](../remediation/regression/UPGRADE-CHECK-REPORT.md).

## 5. Sicherung und Wiederherstellung

| Was | Wie | Hinweis |
|---|---|---|
| Datenbank | `database.cnpg.scheduledBackup.enabled=true`: tägliche Volume-Snapshots, oder das Barman-Cloud-Plugin in Object Storage mit laufender WAL-Archivierung | WAL-Archivierung ermöglicht Point-in-Time-Recovery |
| Konfiguration | Helm-Values in Git; Secrets im Secret-Manager | |
| Workbook-Exporte, CSV-Rechnungen | im ERP und im Dokumentenarchiv | |

Wiederherstellung heißt: einen neuen CloudNativePG-Cluster aus einer Sicherung aufbauen
(optional auf einen Zeitpunkt), dann `helm upgrade --set ...` darauf zeigen lassen oder
`database.mode=external`. Mindestens einmal pro Quartal eine Wiederherstellung testen: Eine
Sicherung, die nie zurückgespielt wurde, ist keine Sicherung.

Desaster-Recovery über Regionen: ein CloudNativePG-*Replica-Cluster* in der zweiten Region,
laufend aus dem Object Storage gespeist; im Ernstfall befördern und die Anwendung darauf
umstellen.

## 6. Überwachung und Alarme

| Signal | Quelle | Alarm, wenn |
|---|---|---|
| API-Verfügbarkeit, Latenz | `/metrics` `ctm_api_request_seconds`, Ingress-Metriken | Fehlerrate oder p95-Latenz hoch |
| Readiness | `/healthz/ready` | länger als 2 Minuten nicht bereit |
| Adapter-Fehler | `:9100/metrics` `ctm_collector_errors_total`, Seite *Zähler & Adapter* | Fehler über mehr als 3 Intervalle |
| Messwerte | `ctm_collector_samples_total` | 5 Minuten keine Samples eines Adapters |
| Worker-Leader | `ctm_worker_is_leader` (Summe über die Pods) | Summe 5 Minuten lang ungleich 1 |
| Worker-Jobs | `ctm_worker_runs_total{status="failed"}`, Tabelle `job_run` | jeder fehlgeschlagene Lauf |
| Datenqualität | Tabelle `alert`, Dashboard | Sprung der Messlücke, Abdeckung unter 99,5 %, PUE unplausibel |
| Abrechnung | Tabelle `alert`: `usage_hold`, `late_usage`, `stale_rate_card` | jeder neue Alarm: ein Operator oder Finance muss entscheiden |
| Audit-Kette | `GET /api/v1/audit/verify` (täglicher Cron) | `valid: false` |
| Datenbank | CloudNativePG-PodMonitor (`database.cnpg.monitoring=true`) | Replikationsverzug, Failover, Plattenbelegung |

Mit `serviceMonitor.enabled=true` (Prometheus-Operator im Cluster) entstehen ein
ServiceMonitor für die API und ein PodMonitor für Worker und Collectors.

## 7. Sicherheits-Checkliste

- [ ] Persönliche Zugänge angelegt; Bootstrap-Token im Secret-Manager abgelegt und rotiert.
- [ ] Demo-Modus aus (`demo.enabled=false`), keine Demo-Tokens in der Datenbank.
- [ ] TLS am Ingress; Zugriff auf das Firmennetz beschränkt oder hinter SSO.
- [ ] Datenbankrolle ist kein Superuser (`/healthz/ready` zeigt keine Warnung).
- [ ] Ein Datenbankkonto pro Dienst (Abschnitt 3.5); `database_account` ist `null` in `/api/v1/audit/verify`.
- [ ] Collectors erreichen nur das Out-of-Band-Netz (`networkPolicy.collectorEgressCIDRs`).
- [ ] Lesende Konten auf BMCs, PDUs und Zählern; Zugangsdaten nur in Kubernetes-Secrets.
- [ ] Redfish mit TLS-Prüfung (`verify_tls` true oder ein CA-Bundle), wo möglich SNMPv3.
- [ ] Das Gateway sendet nur Token-Zahlen, nie Prompts oder Antworten.
- [ ] Audit-Kette täglich geprüft; Datenbank-Sicherungen verschlüsselt.
- [ ] Uhren synchron (NTP/PTP) auf Hosts und Zählern.

## 8. Datenmenge und Aufbewahrung

Das Demo-Rack mit 44 Zählern, gelesen alle 10 bis 60 Sekunden, schrieb im lokalen Test rund
110.000 Messwerte pro Tag, etwa 20 MB pro Tag oder 0,6 GB pro Monat einschließlich Indizes.
Die Gateway-Nutzung wird pro Minute und Key aggregiert und bleibt dadurch klein. Version 0.2.0
hat noch keine automatische Aufbewahrung und keine Partitionierung. Rohmesswerte mindestens 13
Monate aufbewahren (NFR-07) und ältere per geplantem SQL-Job löschen, nachdem die Rechnungen
dieses Zeitraums festgeschrieben sind. Für viele Racks eine Partitionierung von `meter_reading`
nach Tag oder TimescaleDB vorsehen (siehe Kommentar im Schema).

## 9. Release-Prozess

1. Auf einem Branch arbeiten, Pull Request öffnen. Die CI führt Lint, Tests gegen PostgreSQL,
   den Image-Build und `helm lint` aus.
2. `CHANGELOG.md`, die Version in `pyproject.toml`, `src/ctm/__init__.py` und `Chart.yaml`
   (`version` und `appVersion`) anpassen.
3. Mergen, `vX.Y.Z` taggen, Tag pushen. Der Release-Workflow veröffentlicht Image und Chart.
4. Staging aktualisieren, die Prüfungen aus dem Benutzerhandbuch durchführen (Dashboard,
   Rechnung eines Testmandanten, Audit-Prüfung), dann Produktion.

Versionierung: Semantic Versioning. Ein Minor-Release darf Schema hinzufügen (Expand). Ein
Major-Release darf entfernen, was das vorherige Minor-Release nicht mehr nutzt (Contract).
