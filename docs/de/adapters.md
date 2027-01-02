# Zähler M1 bis M6 anbinden

[English](../en/adapters.md) · [README](../../README.de.md)

Die Anwendung liest Zähler über **Adapter**. Ein Adapter liest eine Gerätegruppe über ein
Protokoll. Ein echtes Gerät bindest du in drei Schritten an: eine **Adapter-Instanz**
registrieren (Protokoll, Adresse, Zugangsdaten), die **Zähler** dahinter registrieren (was sie
messen, wo sie sitzen, welches Register oder welcher Pfad gelesen wird) und das Ergebnis auf der
Seite *Zähler & Adapter* prüfen. Ein Neustart ist nicht nötig: Die Collectors laden die
Konfiguration alle paar Sekunden neu.

## 1. Messpunkte

| Punkt | Was | Ebene (`meter.level`) | Typisches Protokoll | Adapter |
|---|---|---|---|---|
| M1 | Facility: Einspeisung Hauptverteilung, USV-Ausgang | `facility`, `feeder`, `ups` | Modbus TCP | `modbus` |
| M2a | Rack-Zuleitung: Abgangskasten an der Stromschiene, Abzweig | `busway` | Modbus TCP, SNMP | `modbus`, `snmp` |
| M2 | Rack-PDU-Eingang oder -Ausgang, Power Shelf | `rack`, `pdu_outlet`, `power_shelf` | SNMP, Redfish | `snmp`, `redfish` |
| M3 | Server oder Compute-Tray (BMC) | `node` | Redfish | `redfish` |
| M4 | GPU | `gpu` | DCGM Exporter (Prometheus) | `dcgm` |
| M5 | Tokens pro Anfrage (Gateway) | (kein Zähler) | HTTPS-Push | Ingest-API |
| M6 | Wärme (CDU, Rücktür-Kühler), das *MT* des Artikels | `cdu` (quantity `thermal`) | Modbus TCP, M-Bus-Gateway | `modbus` |

Für die Rack-Energie nimmt die Verteilung den besten vorhandenen Zähler in dieser Rangfolge:
Rack-Zuleitung (M2a) > Stromschiene > PDU/Power Shelf (M2) > Summe der Server-Zähler (M3).
Registriere mindestens einen pro Rack und M3 plus M4 pro Server, damit GPU-Energie,
Server-Overhead und Rack-Pool getrennt werden können.

## 2. Adapter-Instanz registrieren

Über die API (Operator-Token), mit einem beliebigen HTTP-Werkzeug:

```bash
H="Authorization: Bearer $OPERATOR_TOKEN"
curl -X POST http://localhost:8080/api/v1/registry/adapter_instance -H "$H" \
  -H "Content-Type: application/json" -d '{
    "adapter_id": "hall1-switchboard",
    "adapter_type": "modbus",
    "name": "M1 Netzanalysator, NSHV Halle 1",
    "config": {"host": "10.20.1.15", "port": 502, "timeout_s": 3},
    "interval_s": 60,
    "enabled": true }'
```

| Feld | Bedeutung |
|---|---|
| `adapter_id` | dein Name für diese Gerätegruppe |
| `adapter_type` | `modbus`, `snmp`, `redfish`, `dcgm`, `sim` oder ein Plugin-Typ |
| `config` | Protokolleinstellungen, siehe unten. Nie Passwörter hier eintragen, sondern eine Umgebungsvariable nennen (`password_env`, `community_env`). |
| `interval_s` | Leseintervall. Bei Zählerständen reichen 10 bis 60 s. |
| `enabled` | `false` beendet das Lesen und gibt den Lease frei |

## 3. Zähler registrieren

```bash
curl -X POST http://localhost:8080/api/v1/registry/meter -H "$H" \
  -H "Content-Type: application/json" -d '{
    "meter_id": "FRA1-M1-INCOMER",
    "name": "Einspeisung NSHV",
    "level": "facility", "quantity": "electric", "meter_point": "M1",
    "site_id": "FRA1",
    "adapter_id": "hall1-switchboard",
    "source_ref": "unit=1,addr=0,type=float64,scale=1,power_addr=4,power_type=float32",
    "protocol": "modbus",
    "accuracy_class": "IEC 62053-22 class 0.2S",
    "revenue_grade": true,
    "valid_from": "2026-12-01T00:00:00Z" }'
```

| Feld | Bedeutung |
|---|---|
| `level`, `meter_point` | was der Zähler misst (Tabelle oben) |
| `site_id`, `rack_id`, `node_id`, `gpu_uuid` | wo er sitzt: M1 braucht den Standort, M2a/M2/M6 das Rack, M3 den Server, M4 die GPU |
| `feed` | A oder B bei redundanter Einspeisung; die Rack-Energie ist die Summe beider |
| `parent_meter_id` | optional, der vorgelagerte Zähler (für Plausibilität) |
| `source_ref` | was am Gerät gelesen wird, protokollabhängig (unten) |
| `revenue_grade`, `accuracy_class` | Dokumentation: Darf dieser Zähler auf eine Rechnung? |
| `valid_from`, `valid_to` | wann der Zähler eingebaut oder ausgebaut wurde; ein getauschter Zähler ist eine neue Zeile |

## 4. Protokolle

### Modbus TCP (`modbus`): M1, M2a, M6

`config`: `host` (Pflicht), `port` (502), `timeout_s` (3).

`source_ref`: durch Kommas getrennte Schlüssel=Wert-Paare.

| Schlüssel | Bedeutung | Standard |
|---|---|---|
| `unit` | Modbus-Unit-ID (Slave-ID) | 1 |
| `fc` | 3 = Holding-Register, 4 = Input-Register | 3 |
| `addr` | erstes Register des Energiezählers (0-basierte Protokolladresse) | Pflicht |
| `type` | `float32`, `float64`, `uint32`, `uint64`, `int32` (Big-Endian-Worte) | `float32` |
| `scale` | Faktor nach kWh, z. B. 0,001 für einen Zähler in Wh | 1 |
| `power_addr`, `power_type`, `power_scale` | optionales Leistungsregister, skaliert auf W | |

Die Adressen stehen in der Registerliste im Gerätehandbuch; sie unterscheiden sich je nach
Hersteller und Firmware. Handbücher zählen Register oft ab 1 (40001): für `addr` 1 abziehen.
Sind die Worte vertauscht (Little-Endian-Wortfolge), ein kleines Plugin schreiben oder ein
Gateway verwenden, das umsetzt.

### SNMP v2c (`snmp`): M2, M2a

`config`: `host` (Pflicht), `port` (161), `community_env` (Name der Umgebungsvariable mit der
Community; Standard `CTM_SNMP_COMMUNITY`), `energy_scale` (Faktor nach kWh), `power_scale`
(Faktor nach W), `timeout_s`.

`source_ref`: `energie_oid[,leistungs_oid]`, z. B. `1.3.6.1.4.1.99999.1.2.1,1.3.6.1.4.1.99999.1.3.1`
(die privaten OIDs des Simulators). Die echten OIDs für Energie und Leistung des Eingangs oder
Ausgangs stehen in der MIB deiner PDU. Nur lesende Communities verwenden, in Produktion
SNMPv3 (über einen SNMP-Proxy oder ein Adapter-Plugin auf Basis von pysnmp).

### Redfish (`redfish`): M2, M3

`config`: `base_url` (Pflicht), `username` (lesendes Konto), `password_env` (Name der
Umgebungsvariable mit dem Passwort), `verify_tls` (true, false oder Pfad zu einem CA-Bundle),
`timeout_s`.

`source_ref`: der Redfish-Pfad der Ressource, z. B.

| Gerät | Beispielpfad |
|---|---|
| Server (BMC) | `/redfish/v1/Chassis/1/EnvironmentMetrics` (EnergykWh, PowerWatts) |
| Server, ältere Firmware | `/redfish/v1/Chassis/1/Power` (PowerControl, nur Leistung: geschätzt) |
| Sensor-Ressource | `/redfish/v1/Chassis/1/Sensors/EnergykWh` (Reading, ReadingUnits kW.h) |
| Rack-PDU | `/redfish/v1/PowerEquipment/RackPDUs/1/Mains/AC1` |

Der Adapter liest `EnergykWh`, `PowerWatts`, ein Sensor-`Reading` mit der Einheit `kW.h` oder
`W` oder das veraltete `PowerControl`. Anhang F des Artikels beschreibt den Ressourcenbaum,
Zähler-Resets und Herstellerunterschiede. Prüfe deinen BMC mit dem DMTF Redfish Service
Validator, bevor du den Zahlen vertraust.

### NVIDIA DCGM Exporter (`dcgm`): M4

`config`: `url` (Pflicht, z. B. `http://dcgm-exporter.gpu-operator:9400/metrics`),
`assign_from_label` (optional: `pod` oder `namespace`), `deployment_map` (Regex auf
Deployment-ID), `timeout_s`.

`source_ref` (oder `gpu_uuid` des Zählers): die GPU-UUID. Der Adapter liest
`DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION` (mJ seit dem Laden des Treibers, der Zählerstand) und
`DCGM_FI_DEV_POWER_USAGE` (W). Fehlt das Energiefeld, in der Counter-CSV des Exporters
aktivieren.

Mit Kubernetes-Unterstützung versieht der Exporter jede GPU mit Pod und Namespace, die sie
nutzen. Mit `assign_from_label: pod` und einer Zuordnung wie
`{"^llm70b-fp8": "llm70b-fp8", "^slm8b-": "slm8b-fp8"}` hält der Collector die Tabelle
`gpu_assignment` automatisch aktuell: welche GPU wann welchem Deployment gedient hat. Ohne
das pflegst du die Zuweisungen über `POST /api/v1/registry/gpu_assignment`.

### Simulator (`sim`)

Liest das eingebaute Modell des Beispiel-Racks aus dem Artikel im selben Prozess.
`source_ref` nennt ein Profil: `facility`, `feed:A`, `pdu:A`, `outlet:tor`, `node:r07-gpu01`,
`gpu:<uuid>`, `heat:rdhx`. Der separate Dienst `ctm simulator` spricht die echten Protokolle
(Redfish :8081, DCGM :9400, Modbus TCP :5020, SNMP :1161/udp); damit testest du die echten
Adapter ohne Hardware. `docker compose` macht genau das.

## 5. Zugangsdaten

Passwörter und Communities kommen nie in die Datenbank. Sie gehören in Umgebungsvariablen des
Collectors: bei Docker Compose in eine `.env`-Datei, bei Helm in ein Secret, das in
`collector.extraEnvFromSecret` genannt wird:

```bash
kubectl create secret generic ctm-meter-credentials \
  --from-literal=BMC_PASSWORD='...' --from-literal=CTM_SNMP_COMMUNITY='...'
helm upgrade ctm deploy/helm/cost-per-token-meter --reuse-values \
  --set collector.extraEnvFromSecret=ctm-meter-credentials
```

In der Adapter-Konfiguration dann mit `"password_env": "BMC_PASSWORD"` darauf verweisen.

## 6. Prüfen

- *Zähler & Adapter*: Status `ok`, ein aktueller letzter Messwert, ein *Besitzer*, kein Fehler.
- Auf einen Zähler klicken: Die Energie pro Stunde muss plausibel sein (ein 10-kW-Server: etwa
  10 kWh pro Stunde).
- Dashboard nach der nächsten vollen Stunde: Messlücke und PUE plausibel, Abdeckung nahe 100 %.
- Für einen Tag den Zählerstand am Gerätedisplay mit der Summe in der Anwendung vergleichen.

Was der Collector mit Zählerständen, Resets und Lücken macht, beschreibt
[architecture.md, Abschnitt 3.1](architecture.md#31-zählerstände-statt-leistungswerte).

## 7. Einen eigenen Adapter schreiben

Alles, was einen Energiezählerstand oder einen Leistungswert liefert, kann ein Adapter werden:
OPC UA, BACnet, M-Bus, eine Hersteller-REST-API, ein CSV-Export aus dem DCIM. Die
Schnittstelle:

```python
# my_company_ctm/opcua_adapter.py
import datetime as dt
from ctm.adapters.base import AdapterError, MeterAdapter, Sample, register

@register
class OpcUaAdapter(MeterAdapter):
    type = "opcua"
    description = "OPC-UA-Server der Gebäudeleittechnik"
    meter_points = ("M1", "M6")
    config_doc = {"endpoint": "opc.tcp://glt:4840 (Pflicht)", "username": "lesender Benutzer",
                  "password_env": "Umgebungsvariable mit dem Passwort"}

    def __init__(self, adapter_id, config, meters):
        super().__init__(adapter_id, config, meters)
        if not self.config.get("endpoint"):
            raise AdapterError("endpoint fehlt")
        # hier die Verbindung öffnen

    def read(self, now: dt.datetime) -> list[Sample]:
        out = []
        for m in self.meters:                      # Zeilen der Tabelle meter für diesen Adapter
            node_id = m["source_ref"]              # z. B. "ns=2;s=NSHV1.EnergieGesamt"
            kwh = ...                              # Zählerstand lesen, in kWh umrechnen
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=kwh, power_w=None))
        return out

    def close(self):
        pass                                       # Verbindung schließen
```

Regeln:

1. Einen **kumulierten Zählerstand in kWh** zurückgeben, wenn das Gerät einen hat; nur
   Leistung ergibt lediglich `estimated`-Intervalle.
2. Eine Exception werfen, wenn das Gerät nicht lesbar ist. Der Collector vermerkt den Fehler,
   lässt die anderen Adapter weiterlaufen und füllt die Lücke später mit einem
   gekennzeichneten Intervall. Bei einem Lesefehler nie Nullen zurückgeben.
3. Keinen wichtigen Zustand zwischen zwei Lesevorgängen halten: Den letzten Zählerstand
   speichert der Collector in der Datenbank, damit ein anderes Replikat weitermachen kann.
4. Die Klasse in ein eigenes Python-Paket legen und unter der Entry-Point-Gruppe
   `ctm.adapters` registrieren:

```toml
# pyproject.toml deines Pakets
[project.entry-points."ctm.adapters"]
opcua = "my_company_ctm.opcua_adapter"
```

Das Paket ins Image installieren (`FROM ghcr.io/<owner>/cost-per-token-meter` plus
`pip install my-company-ctm`). Der Collector lädt es beim Start; der neue Typ erscheint unter
*Verfügbare Adaptertypen*. Das Parsen mit Unit-Tests absichern, wie `tests/test_units.py` es
für Redfish, DCGM, Modbus und SNMP tut.
