# HA-07.1z61 · Rechnungsabschluss und Snapshot

**Laborergebnis vom 18. Dezember 2026** · 31 finale Rechnungen, 31 Übergänge und 31 Snapshots. Beide Vergleiche der IDs ergaben null Abweichungen.

## Was der Test belegt

Die zweite Sitzung liest den Bestand in einer gemeinsamen schreibgeschützten Transaktion mit REPEATABLE READ. Jede finale Rechnung hat genau einen protokollierten Übergang und einen Snapshot. Bei allen 31 Rechnungen sind Abschlusszeitpunkt und mindestens eine Position vorhanden. Kein Positionsbetrag fehlt, die Summe stimmt mit dem Kopf überein. Jeder Snapshot lässt sich als JSON-Objekt lesen und seine SHA-256-Prüfsumme stimmt. Am Ende halten die beiden geprüften Sitzungen keine Advisory Locks.

Die gespeicherten Rechnungen stammen aus mehreren Phasen des Versuchs. Die jeweiligen Schutzregeln unterscheiden sich. Der abschließende Abgleich prüft gemeinsame Eigenschaften. Ein passender Hash allein belegt weder die Herkunft noch die fachliche Richtigkeit der Daten.

## Reproduktion im isolierten Labor

Getestet unter Windows mit PowerShell 5.1, Git, Python 3.12 und Docker Desktop mit Linux-Containern. Benötigt werden der Kontext `desktop-linux` und beide lokalen Images. Die IDs sind lokale Image-IDs. Andere Images erfordern eine gesonderte Prüfung. CPU-, RAM- und Durchsatzminima wurden nicht ermittelt.

| Bestandteil | Getesteter Stand |
|---|---|
| Git HEAD | `e6e573645f1498e5b6cb0e51fdaf3ccfb6ae6d0e` |
| PostgreSQL 16.16 | `sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6` |
| CTM-Client | `sha256:40a4694a9186dd68a6f212f2d6cb4aa16d83f59a9d9fe964f63b3d9c6b2b7e6f` |
| Eingebettete Vorschau 0003 | `5637d17cb0cbf5854ff92303105e69c514dbe9ec76cd31a69f1444ef9ab067a1` |

1. Paket entpacken und Prüfsummen mit SHA256SUMS vergleichen. Das Skript vor dem Start lesen.
2. Im Projektstamm mit `git rev-parse HEAD` den Stand prüfen. Die Migrationen 0001 und 0002 kommen aus Git. Das Skript ergänzt 0003 und weitere Laborfunktionen in der temporären Datenbank.
3. Den gesamten Inhalt von `HA-07-1z61-Gesamtabgleich.txt` in Windows PowerShell einfügen. Der Runner nutzt einen isolierten Datenbankcontainer und einen Client im selben Netzwerk-Namespace. Kein Zugriff auf die laufende CTM-Datenbank ist erforderlich.
4. Die Zeilen mit `audit61`, die Sperrkontrolle und die Abschlussmeldung mit dem Protokollauszug vergleichen. Bei Abweichungen den ersten Fehler und den vorhergehenden Testfall sichern.
5. Die Ausgabe zur Containerentfernung prüfen. Falls sie fehlt, mit `docker --context desktop-linux ps -a --filter name=ctm-runner-` nachsehen. Die eingesandte Ausgabe endet bei PASS.

## Befunde und Grenzen

- Änderungen an Live-Messwerten können die spätere Trace-Ausgabe verändern. Der Labor-Snapshot bewahrt den geprüften Stand. Die Anwendung muss die historische Ansicht eindeutig kennzeichnen.
- Nach Freigabe der Sperre gelangen vier gezielte Wiederholungen. Bei fortbestehender Sperre blieben vier Entwürfe erhalten. Vier spätere Aufträge schlossen sie ab. Doppelte Aufrufe änderten weder Zeitstempel noch Snapshot.
- Im separaten Lastvergleich wurden alle 320 Anfragen beim ersten Versuch verarbeitet und zurückgerollt. Wait10 erreichte 9,279 ms P95, Wait10 mit optionaler Wiederholung 9,897 ms. Die jeweiligen Mediane des Schreibdurchsatzes betrugen 317,6 und 319,2 TPS. Keine Aussage über die Häufigkeit erfolgreicher Wiederholungen unter natürlicher Last.
- In z57 scheiterten zwei Wait10-Anfragen. Eine lange Schreiboperation im selben Messfenster ist kein Kausalnachweis.
- F-01 bleibt offen. Überschneidungen zwischen Gateway- und Request-Daten können zu doppelter Abrechnung führen. Die Übereinstimmung von Kopf und Positionen erkennt diesen Fall allein nicht.

## Nächster Schritt

Die Laborfunktionen von den vorgesehenen Migrationen trennen. Danach den unveränderten Anwendungspfad mit neuen und bestehenden Rechnungen prüfen, einschließlich fehlender historischer Snapshots und doppelter Abschlussaufträge. Die Laborergebnisse geben keine Produktionsversion frei.
