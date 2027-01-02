# Benutzerhandbuch

[English](../en/user-guide.md) · [README](../../README.de.md)

Dieses Handbuch führt durch die Web-Oberfläche und die häufigsten Aufgaben: vom ersten Blick
auf das Demo-Rack bis zu eigenen Zählern, Tools, Preisen und Rechnungen. Die Begriffe folgen
dem Artikel *„What Does a Token Really Cost?“*: **EOT** = Output-Äquivalent-Tokens,
**nützliche EOT** = EOT erfolgreicher Anfragen, **J pro nützlichem EOT** = Energie pro
nützlichem Token. Die Bezeichnungen in *kursiv* sind die der deutschen Oberfläche.

## 1. Anmelden

Öffne die Web-Oberfläche (lokal: <http://localhost:8080>) und gib ein Zugangs-Token ein. Die
Sprache stellst du oben rechts mit EN/DE um. Das Menü zeigt nur die Seiten, die deine Rolle
nutzen darf.

| Rolle | Seiten |
|---|---|
| operator, finance, auditor | alle Seiten |
| tenant_admin, tenant_viewer | Nutzung, Rechnungen, Katalog, Router, Mandanten & Zugänge (nur eigener Mandant) |

Neue Zugänge legt ein Operator auf der Seite *Mandanten & Zugänge* an oder mit
`ctm create-principal <name> <rolle> [--tenant <mandant>]`. Das Token wird einmal angezeigt;
gespeichert wird nur sein SHA-256-Hash.

## 2. Übersicht (Dashboard)

![Dashboard](../images/de-dashboard.png)

Oben wählst du den Zeitraum (letzte 24 Stunden, 7 Tage, 30 Tage oder frei). Die Kacheln
zeigen die fünf KPIs des 90-Tage-Piloten aus dem Artikel, dazu PUE und Adapter-Zustand:

| Kachel | Bedeutung | Gutes Zeichen |
|---|---|---|
| Vollkosten pro 1 Mio. nützliche EOT | alle Kosten des Zeitraums geteilt durch nützliche EOT | stabil oder fallend |
| Energieanteil an den Vollkosten | Strom und Leistungspreis in den Vollkosten | etwa 6 % im Beispiel-Rack |
| Verlustquote | EOT fehlgeschlagener Anfragen geteilt durch alle EOT | niedriger einstelliger Prozentwert |
| Energie am Gebäudezähler | IT-Energie × PUE | |
| Messlücke | Rack-Zähler minus Summe der Server-Zähler | stabil; ein Sprung bedeutet ein Zählerproblem |
| PUE (gemessen) | M1-Gebäudezähler geteilt durch die Summe der Rack-Zähler | plausibel für deinen Standort |
| Adapter in Ordnung | in den letzten Minuten erfolgreich gelesene Adapter | alle |

Darunter: Facility-Energie pro Stunde und Deployment, der Kostenstapel, eine Tabelle pro
Deployment (J pro nützlichem EOT, Kosten pro 1 Mio. nützliche EOT), eine Tabelle pro Tool und
offene Alarme.
Ein Operator oder Finance quittiert einen Alarm über die API (`POST /api/v1/alerts/{id}/ack`). Die Version der
Anwendung steht am Ende jeder Seite.

## 3. Zähler & Adapter

![Zähler](../images/en-meters.png)

- **Adapter-Instanzen**: eine Zeile pro Gerätegruppe und Protokoll, mit Status, letztem
  Lesevorgang, letztem Fehler und dem Replikat (*Besitzer*), das den Lease hält.
- **Zähler**: jeder Zähler mit Messpunkt (M1, M2a, M2, M3, M4, M6), Ebene, Protokoll,
  Genauigkeitsklasse, letzter Leistung und letztem Messwert. Ein Klick auf einen Zähler
  zeigt seine Energie pro Stunde. Die API (`/api/v1/meters/{id}/readings`) liefert dazu die
  Zahl der Intervalle pro Stunde und wie viele davon gekennzeichnet sind (geschätzt oder
  Lücke gefüllt).
- **Verfügbare Adaptertypen**: die installierten Adapter mit ihren Konfigurationsschlüsseln.

Eigene Zähler anbinden: [adapters.md](adapters.md).

## 4. Verteilung

Zeigt pro Stunde und Deployment: GPU-kWh (M4), Server-Overhead (M3 − M4), Anteil am
Rack-Pool, IT-kWh, PUE, Facility-kWh, nützliche EOT und J pro nützlichem EOT. Die Summe der
IT-kWh einer Stunde ist gleich der gemessenen Rack-Energie.

*Verteilung neu berechnen* (Operator) rechnet den gewählten Zeitraum mit den damals gültigen
Parametern neu. Das brauchst du nach der Korrektur eines Parameters, einer GPU-Zuweisung oder
nach spät eingetroffenen Messwerten. Für die letzten 3 Stunden macht der Worker das
automatisch.

## 5. Kosten & Preise

![Kosten](../images/en-costs.png)

- **Kostenstapel pro Rack**: Abschreibung, Facility, Betrieb, Strom, Leistungspreis und ihr
  Anteil.
- **Pro Deployment**: Energiekosten, Fixkosten, Vollkosten, Vollkosten pro 1 Mio. nützliche
  EOT, reine Energiekosten pro 1 Mio. nützliche EOT.
- **Preisliste pro 1 Mio. Token**: Preis pro Token-Klasse (Input, Cache Write, Cache Read,
  Output, Reasoning) = Vollkosten pro EOT × Gewicht × (1 + Marge).
- *Als Preisblatt veröffentlichen* (Finanzen): speichert die Preisliste mit *Gültig ab*.
  Rechnungen verwenden das zum Nutzungszeitpunkt gültige Preisblatt. Ändern sich Nutzung,
  Energie oder Kosten des Zeitraums später und würde ein Preis um mehr als 1 Prozent abweichen,
  zeigt die Übersicht den Alarm `stale_rate_card`. Die veröffentlichten Preise bleiben, und du
  entscheidest, ob du neu veröffentlichst.

## 6. Nutzung

![Nutzung](../images/en-usage.png)

Tokens pro Klasse, Anfragen, fehlgeschlagene Anfragen, EOT und nützliche EOT, gruppiert nach
Tool, Mandant, Deployment, Stunde oder Tag. Ein Mandant sieht nur seine eigenen Tools. Das
ist die Grundlage für Showback, die erste Stufe des Einführungswegs im Artikel (Showback,
Schattenrechnung, Chargeback, externe Abrechnung).

## 7. Rechnungen

![Rechnungen](../images/en-invoices.png)

1. Mandant und Zeitraum wählen (Ende exklusiv, z. B. 2026-12-01 bis 2027-01-01) und
   *Rechnungsentwurf erzeugen* (Finanzen). Der Vertrag des Mandanten bestimmt die Art:
   - **token**: Nutzung pro Deployment und Token-Klasse zu den Preisen des Preisblatts;
   - **three_part**: Kapazitätsentgelt für reservierte GPUs, Nutzungsentgelt,
     Energiepreis-Anpassung (Facility-kWh × (aktueller Lieferpreis − Basispreis des Vertrags)).
2. Positionen prüfen. *Herleitung* zeigt die Nutzungsdatensätze, die Energie-Stunden der
   Deployments und die Messwerte pro Zähler und Qualitätskennzeichen, die dahinterstehen.
   Ein Entwurf zeigt Live-Daten. Eine festgeschriebene Rechnung zeigt den Nachweis, der mit ihr
   eingefroren wurde, und *Live-Daten zeigen* wechselt zu den heutigen Daten. Rechnungen, die vor
   dieser Funktion festgeschrieben wurden, haben keinen Nachweis, und die Seite sagt das.
3. *Festschreiben* macht die Rechnung unveränderlich. *Korrektur erstellen* bei einer
   festgeschriebenen Rechnung erzeugt einen neuen Entwurf: Er schreibt die alten Positionen gut
   und berechnet den Zeitraum neu, seine Summe ist also die Differenz. Andere Rechnungen des
   Mandanten dürfen sich mit dem Zeitraum nicht überschneiden. Haben sich Nutzung, Preise, Energie oder Vertrag seit dem Entwurf
   geändert, muss der Entwurf erst neu erzeugt werden. Erst nach Ende des Zeitraums festschreiben. Ungeklärte Nutzung hält beide Schritte an;
   die Meldung nennt den Grund (Abschnitt 14). Ein Entwurf ohne Positionen lässt sich nicht
   festschreiben.
4. *CSV für ERP* lädt die Positionen mit den Info-Spalten kWh und CO2e herunter.

## 8. Katalog: Modelle und Nicht-KI-Tools

![Katalog](../images/en-catalog.png)

Ein **Deployment** ist alles, was Anfragen beantwortet: ein großes Sprachmodell, ein kleines
Modell, ein Gradient-Boosted-Trees-Modell, eine Regel-Engine, ein semantischer Cache oder eine
externe API. Jedes hat eine *Stufe* (T0 kein Modell, T1 klassisches ML, T2 kleines
Sprachmodell, T3 großes Sprachmodell, T4 Reasoning und Tools), eine *Art* und freie
**Attribute**.

**Merkmale (erweiterbar)** legen fest, welche Attribute es gibt: Schlüssel, Beschriftung auf
Englisch und Deutsch, Datentyp (number, integer, text, boolean, enum), Einheit, für welche
Arten sie gelten und ob sie Pflicht sind. Beispiel: `quantization` (enum: fp16, fp8, int4) für
die Art `llm` oder `trees` (integer) für die Art `ml`. Nach dem Speichern erscheint das Feld im
Formular jedes passenden Deployments, und die API prüft es. Keine Codeänderung nötig.

*Deployment oder Tool hinzufügen* legt einen neuen Eintrag an. Deployments auf GPUs bekommen
ihre Energie über GPU-Zuweisungen (DCGM-Labels oder Registry-API). Tools ohne eigene GPUs
(T0, T1 auf CPU) bekommen die Energie der Server, auf denen sie laufen, oder nur einen Anteil
an den Fixkosten.

## 9. Router

![Router](../images/en-router.png)

- **Was der Router liest (letzte 24 h)**: pro Deployment und Stunde J pro nützlichem EOT,
  Kosten pro 1 Mio. nützliche EOT, Verluste, Last. Das sind die Eingangsdaten eines
  kostenbewussten Routers (Artikel: *A Router That Knows What a Token Costs*).
- **Routing-Regeln**: pro App und Aufgabentyp (tabellarische Entscheidung, Klassifizieren,
  Extrahieren, Antworten, Generieren, Agent): zulässige Stufen, Qualitätsmetrik und Zielwert,
  ob die Antwort deterministisch sein muss, maximale Latenz und ob die Arbeit in Stunden mit
  billigerem oder grünerem Strom verschoben werden darf. Mandanten-Admins pflegen die Regeln
  ihrer eigenen Apps.
- **Routing-Mix**: Anteil der Anfragen und EOT pro Stufe und Tag. Dass sich der Mix von T4
  nach T0 bis T2 verschiebt, ist der Sinn des Routers.

Die Anwendung misst und bepreist; sie routet selbst keine Anfragen. Dein Gateway oder Router
liest diese Zahlen über die API (`GET /api/v1/router/input`).

## 10. Mandanten & Zugänge

Mandanten, ihre Tools (Apps), API-Keys, Verträge und Zugänge. Ein API-Key gehört zu einer App,
eine App zu einem Mandanten: So finden die Nutzungsdatensätze des Gateways ihren Mandanten.
Verträge sind über *Gültig ab* versioniert.

## 11. Parameter

Alle Parameter des Workbooks (Zellen B6 bis B39) und die Schwellwerte der Datenqualität, jeweils
mit aktuellem Wert und Historie. *Neue Version anlegen* überschreibt nie: Du fügst einen Wert
mit *Gültig ab* und einer Geltung (global, Standort oder Rack; die spezifischste gewinnt) hinzu.
Beispiele: Token-Gewichte, Strom-Lieferpreis, PUE (falls nicht gemessen), Abschreibung, Marge,
Emissionsfaktor.

## 12. Excel-Arbeitsmappe

- **Begleit-Arbeitsmappe importieren (Beispieltag)**: Workbook v1.5 hochladen (oder deine
  Kopie mit eigenen Zahlen). Die Zählerwerte und die Token-Nutzung des Tages werden in den
  Standort `WORKBOOK`, Rack `WORKBOOK-R1` importiert und verteilt. Das Dashboard zeigt dann die
  Ergebnisse des Workbooks: 530,8 kWh pro Tag, 0,70 $ pro 1 Mio. nützliche EOT, 2,04 J (A) und
  0,38 J (B).
- **Ein Rack und einen Tag in das Arbeitsmappen-Layout exportieren**: füllt die
  Eingabezellen der Workbook-Vorlage mit Messdaten. Excel rechnet die Formeln beim Öffnen neu;
  so kannst du die Anwendung mit deiner eigenen Tabelle vergleichen.
- **Flacher Export eines beliebigen Zeitraums (nur Werte)**: ein Blatt pro Ergebnis für eigene
  Auswertungen.

## 13. Audit & Jobs

- **Audit-Log**: jede Änderung an Stammdaten, Parametern, Verträgen, Rechnungen und Zugängen,
  mit wer, wann, altem und neuem Wert. *Hash-Kette prüfen* rechnet die Kette nach und meldet
  die gebrochenen Einträge, falls jemand die Datenbank direkt verändert hat. Dabei werden auch die
  eingefrorenen Nachweise aller festgeschriebenen Rechnungen geprüft.
- **Nutzungsquellen**: welche Quellen für welchen Mandanten zählen und welche Konten für sie senden
  dürfen (Abschnitt 14).
- **Job-Läufe**: jeder Lauf des Workers (Rollup, Verteilung, Qualität) mit Dauer und Ergebnis.
  **Datenqualität**: Messlücke, Abdeckung (Anteil gemessener Intervalle) und PUE pro Tag.

## 14. Token-Nutzung aus dem Gateway senden (M5)

Lege einen Zugang mit der Rolle `ingest` an und sende aggregierte Datensätze, z. B. pro Minute:

```bash
curl -X POST http://localhost:8080/api/v1/ingest/usage \
  -H "Authorization: Bearer $INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"records":[{"ts_start":"2026-12-15T10:00:00Z","ts_end":"2026-12-15T10:01:00Z",
       "api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8",
       "input":21000,"cache_write":14000,"cache_read":300000,"output":11000,
       "reasoning":7000,"requests":9,"failed":0}]}'
```

Derselbe Datensatz noch einmal gesendet ersetzt den alten (idempotent). Bis zu 50.000
Datensätze pro Aufruf. Mit OpenTelemetry schickst du die `gen_ai.usage.*`-Attribute der Spans
an `/api/v1/ingest/requests`. Nie Prompts oder Antworten senden: Die Anwendung braucht sie
nicht und speichert sie nicht.

### Eine neue Quelle bestätigen

Sendet ein Konto zum ersten Mal Nutzung eines Mandanten unter einem neuen Quellennamen
(`source`, Standard `gateway`, für Einzelanfragen `request_rollup`), speichert die Anwendung die
Nutzung, rechnet sie aber nicht ab. Die Übersicht zeigt den Alarm `usage_hold` mit
`UNCONFIRMED_SOURCE`. Ein Operator öffnet **Audit & Jobs**, prüft unter *Nutzungsquellen* Mandant,
Quelle und Konto, wählt *Quelle bestätigen* und gibt einen Grund ein. Danach zählt auch die
Nutzung, die schon gespeichert ist.

Der Name gehört dem Konto, das zuerst gesendet hat. Jedes andere Konto erhält Status 403, bis ein
Operator es dort zulässt. Du kannst eine Quelle auch vor der ersten Lieferung mit
`POST /api/v1/usage/sources` bestätigen; lasse dann auch ihr Konto zu:

```bash
curl -X POST http://localhost:8080/api/v1/usage/sources \
  -H "Authorization: Bearer $OPERATOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"tenant_id":"engineering","source":"gateway","action":"confirm","reason":"neues Gateway, geprüft"}'
# "action":"allow" und "revoke" brauchen zusätzlich "account":"<Principal-ID>"
```

Quellen von vor dem Update sind bereits bestätigt.

### Mehrere Quellen für dieselbe Arbeit

Meldet nur eine Quelle die Nutzung eines API-Keys, genügt ihre Bestätigung. Überschneiden sich
zwei Quellen, z. B. die Gateway-Aggregate und `/api/v1/ingest/requests`, lässt sich an den
Summen nicht erkennen, ob sie dieselbe Arbeit beschreiben. Die Anwendung sperrt diese
Stunden und rechnet sie nicht ab, bis ein Operator entscheidet:

- **single_source**: Eine Quelle (`primary`) zählt, die anderen (`feeds`) bleiben als Nachweis.
- **event_identity**: Alle Quellen senden Ereignis-IDs, jede ID zählt einmal. Ergänze die
  Nutzungsdatensätze um `record_id`, `event_namespace` und `events` (`event_id`, `ts`,
  `status`, Tokens). Die Einzelanfragen verwenden ihre `request_id`.

Mit einer Regel muss jede zählende Quelle außerdem jede volle Stunde mit ihren Summen
bestätigen, auch eine Stunde ohne Nutzung. Die Einzelanfragen heißen `request_rollup`.

```bash
# die Entscheidung
curl -X POST http://localhost:8080/api/v1/usage/policies \
  -H "Authorization: Bearer $OPERATOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8","mode":"single_source",
       "primary":"gateway","feeds":["request_rollup"],
       "valid_from":"2027-01-01T00:00:00Z","reason":"gateway export is contractual"}'

# die Bestätigung einer Stunde
curl -X POST http://localhost:8080/api/v1/ingest/coverage \
  -H "Authorization: Bearer $INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"windows":[{"ts_start":"2027-01-01T10:00:00Z","ts_end":"2027-01-01T11:00:00Z",
       "api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8","source":"gateway",
       "evidence_ref":"gw-export-4711","requests":540,"failed":0,"input":1260000,
       "cache_write":840000,"cache_read":18000000,"output":660000,"reasoning":420000}]}'
```

`GET /api/v1/usage/holds` zeigt offene Stunden mit Grund. Eine Regel gilt ab `valid_from`,
einer vollen Stunde, wenn du volle Stunden bestätigst. Sie darf in der Vergangenheit
beginnen, um gesperrte Stunden zu klären. Festgeschriebene Rechnungen ändern sich nie.
Ändert sich später ihre Nutzung, zeigt die Übersicht den Alarm `late_usage`, und du
entscheidest über eine Korrektur.

Eine `request_id` muss über alle Mandanten eindeutig sein. Kommt eine Anfrage mit anderem
Inhalt noch einmal, wird ihre Stunde gesperrt. `GET /api/v1/usage/conflicts` zeigt diese
Anfragen, und ein Operator entscheidet mit `POST /api/v1/usage/conflicts/{id}` und
`{"decision":"keep","reason":"..."}` (die erste Fassung zählt) oder `"replace"` (die spätere).

Antwortet die API mit Status 503, wurde nichts gespeichert. Sende denselben Aufruf nach den in
`Retry-After` genannten Sekunden noch einmal. Status 422 bedeutet, dass die Daten selbst
falsch sind.

## 15. Die API nutzen

Alles aus der Oberfläche gibt es auch über die REST-API; die interaktive Dokumentation liegt
unter `/docs`. Beispiele:

```bash
H="Authorization: Bearer demo-finance-token"
curl -s -H "$H" "http://localhost:8080/api/v1/dashboard?start=2026-12-14T00:00:00Z&end=2026-12-15T00:00:00Z"
curl -s -H "$H" "http://localhost:8080/api/v1/usage?group_by=app"
curl -s -H "$H" "http://localhost:8080/api/v1/costs"
```

## 16. Häufige Fragen

**Die Messlücke beträgt 6 Prozent. Ist das ein Fehler?** Nein. Der Rack-Zähler sieht auch
Switches, PDU-Verluste und Lüfter, die kein Server-Zähler sieht. Die Lücke wird als Rack-Pool
auf die Deployments verteilt. Achte auf Veränderungen, nicht auf null.

**Warum steigt J pro nützlichem EOT, wenn Anfragen fehlschlagen?** Fehlgeschlagene Anfragen
haben Energie verbraucht, aber nichts Nützliches geliefert. Das ist die Verlustquote.

**Kann ich die Zahlen für Rechnungen verwenden?** Erst nachdem du Zähler, Parameter und die
rechtlichen Anforderungen selbst geprüft hast. Siehe [DISCLAIMER.md](../../DISCLAIMER.md).
