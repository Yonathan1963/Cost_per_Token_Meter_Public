# Bekannte Probleme

[English](../en/known-issues.md) · [Zurück zur Dokumentation](../../README.de.md)

## KI-001 – Anmeldung in einem bestehenden Microsoft-Edge-Profil

**Status** · Offen, Ausweichlösung bestätigt · **Beobachtet** · 15.12.2026 unter Windows 11 Pro 25H2

**Schnelle Abhilfe:** Öffne [die lokale Demo](http://localhost:8080) in Firefox, in Edge InPrivate oder in einem neuen Edge-Profil ohne Microsoft-Anmeldung. Das bisherige Profil kann bestehen bleiben.

### Beobachtung

Bei der lokalen Demo konnte der Benutzer im ursprünglichen Edge-Profil die Anmeldung über das Feld „Zugangstoken“ nicht abschließen. Die Anmeldung als Demo-Operator funktionierte unter denselben lokalen Testbedingungen in drei Vergleichsumgebungen.

| Umgebung | Anmeldung |
| --- | --- |
| Bestehendes Edge-Profil | Fehlgeschlagen |
| Dasselbe Profil nach Deaktivierung von EdgeKeePass | Fehlgeschlagen |
| Edge InPrivate | Erfolgreich |
| Neues Edge-Profil ohne Microsoft-Anmeldung | Erfolgreich |
| Firefox im normalen Fenster | Erfolgreich |

### Technische Einordnung

Der frühere Tastaturfehler wurde in Commit `8f49df5` korrigiert. Der Fix ist Teil von `v0.1.1` und war im betroffenen Browser geladen. Das Feld `#tok` zeigte nach dem Deaktivieren der Erweiterung weder deren zusätzliche CSS-Klassen noch `readonly` oder `disabled`. Der Fehler blieb bestehen. Ein erneuter Versuch mit deaktiviertem Cache und der alternative Host `127.0.0.1` brachten keine Abhilfe.

Die Ursache ist offen. Der Vergleich belegt weder einen Defekt des Profils noch einen ursächlichen Zusammenhang mit EdgeKeePass oder der Microsoft-Anmeldung. Die genaue lokale Image-Version wurde bei diesem Test nicht separat erfasst.

### Nachtest und Abschluss

1. Edge-Version, Betriebssystem und laufende Anwendungsversion dokumentieren. Im ursprünglichen Profil und im Vergleichsprofil dieselbe URL und dieselbe Demo-Rolle verwenden.
2. Tippen, Rücktaste und Einfügen getrennt testen. Festhalten, ob das Feld Zeichen annimmt und behält.
3. Per Schaltfläche und in einer zweiten Sitzung per Enter anmelden. Im Netzwerkprotokoll für `GET /api/v1/me` nur festhalten, ob die Anfrage erfolgte und welchen HTTP-Status sie lieferte.
4. Eine Abhilfe im ursprünglich betroffenen Profil nach einem Browserneustart wiederholen. Erst bei erfolgreicher Eingabe und Anmeldung auf beiden Wegen sowie bestandenem Vergleichstest den Status aktualisieren.

Keine Tokens, Autorisierungsheader, Cookies oder unbereinigten Netzwerkprotokolle in Issues oder Commits aufnehmen.
