# Connecting Meters M1 to M6

[Deutsch](../de/adapters.md) · [README](../../README.md)

The application reads meters through **adapters**. An adapter reads one group of devices
over one protocol. You connect a real device in three steps: register an **adapter
instance** (protocol, address, credentials), register the **meters** behind it (what they
measure, where they sit, which register or path to read), and check the result on the page
*Meters & adapters*. No restart is needed: collectors reload the configuration every few
seconds.

## 1. Meter points

| Point | What | Level (`meter.level`) | Typical protocol | Adapter |
|---|---|---|---|---|
| M1 | facility: switchboard incomer, UPS output | `facility`, `feeder`, `ups` | Modbus TCP | `modbus` |
| M2a | rack feed: busway tap-off, branch circuit | `busway` | Modbus TCP, SNMP | `modbus`, `snmp` |
| M2 | rack PDU inlet or outlet, power shelf | `rack`, `pdu_outlet`, `power_shelf` | SNMP, Redfish | `snmp`, `redfish` |
| M3 | server or compute tray (BMC) | `node` | Redfish | `redfish` |
| M4 | GPU | `gpu` | DCGM exporter (Prometheus) | `dcgm` |
| M5 | tokens per request (gateway) | (not a meter) | HTTPS push | ingest API |
| M6 | heat (CDU, rear-door heat exchanger), the *MT* of the article | `cdu` (quantity `thermal`) | Modbus TCP, M-Bus gateway | `modbus` |

For the rack energy the allocation uses the best available meter in this order: rack feed
(M2a) > busway > PDU/power shelf (M2) > sum of node meters (M3). Register at least one per
rack, and M3 plus M4 per node, so that GPU energy, node overhead and the rack pool can be
separated.

## 2. Register an adapter instance

On the API (operator token), or in the registry with any HTTP tool:

```bash
H="Authorization: Bearer $OPERATOR_TOKEN"
curl -X POST http://localhost:8080/api/v1/registry/adapter_instance -H "$H" \
  -H "Content-Type: application/json" -d '{
    "adapter_id": "hall1-switchboard",
    "adapter_type": "modbus",
    "name": "M1 power analyzer, LV switchboard hall 1",
    "config": {"host": "10.20.1.15", "port": 502, "timeout_s": 3},
    "interval_s": 60,
    "enabled": true }'
```

| Field | Meaning |
|---|---|
| `adapter_id` | your name for this device group |
| `adapter_type` | `modbus`, `snmp`, `redfish`, `dcgm`, `sim` or a plugin type |
| `config` | protocol settings, see below. Never put passwords here: name an environment variable instead (`password_env`, `community_env`). |
| `interval_s` | read interval. Counters: 10 to 60 s are enough. |
| `enabled` | `false` stops reading and releases the lease |

## 3. Register the meters

```bash
curl -X POST http://localhost:8080/api/v1/registry/meter -H "$H" \
  -H "Content-Type: application/json" -d '{
    "meter_id": "FRA1-M1-INCOMER",
    "name": "Main LV switchboard incomer",
    "level": "facility", "quantity": "electric", "meter_point": "M1",
    "site_id": "FRA1",
    "adapter_id": "hall1-switchboard",
    "source_ref": "unit=1,addr=0,type=float64,scale=1,power_addr=4,power_type=float32",
    "protocol": "modbus",
    "accuracy_class": "IEC 62053-22 class 0.2S",
    "revenue_grade": true,
    "valid_from": "2026-12-01T00:00:00Z" }'
```

| Field | Meaning |
|---|---|
| `level`, `meter_point` | what the meter measures (table above) |
| `site_id`, `rack_id`, `node_id`, `gpu_uuid` | where it sits: M1 needs the site, M2a/M2/M6 the rack, M3 the node, M4 the GPU |
| `feed` | A or B for redundant feeds; the rack energy is the sum of both |
| `parent_meter_id` | optional, the upstream meter (for plausibility) |
| `source_ref` | what to read on the device, protocol specific (below) |
| `revenue_grade`, `accuracy_class` | documentation: may this meter be used on an invoice? |
| `valid_from`, `valid_to` | when the meter was installed or removed; a swapped meter is a new row |

## 4. Protocols

### Modbus TCP (`modbus`): M1, M2a, M6

`config`: `host` (required), `port` (502), `timeout_s` (3).

`source_ref`: comma-separated key=value pairs.

| Key | Meaning | Default |
|---|---|---|
| `unit` | Modbus unit id (slave id) | 1 |
| `fc` | 3 = holding registers, 4 = input registers | 3 |
| `addr` | first register of the energy counter (0-based protocol address) | required |
| `type` | `float32`, `float64`, `uint32`, `uint64`, `int32` (big-endian words) | `float32` |
| `scale` | factor to kWh, for example 0.001 for a counter in Wh | 1 |
| `power_addr`, `power_type`, `power_scale` | optional power register, scaled to W | |

Take the addresses from the register map in the device manual; they differ by manufacturer
and firmware. Manuals often count registers from 1 (40001): subtract 1 for `addr`. If words
are swapped (little-endian word order), write a small plugin or use a gateway that converts.

### SNMP v2c (`snmp`): M2, M2a

`config`: `host` (required), `port` (161), `community_env` (name of the environment
variable that holds the community string; default `CTM_SNMP_COMMUNITY`), `energy_scale`
(factor to kWh), `power_scale` (factor to W), `timeout_s`.

`source_ref`: `energy_oid[,power_oid]`, for example
`1.3.6.1.4.1.99999.1.2.1,1.3.6.1.4.1.99999.1.3.1` (the simulator's private OIDs). Take the
real OIDs of the inlet or outlet energy and power from the MIB of your PDU. Use read-only communities and, in production, SNMPv3 (through an SNMP
proxy or an adapter plugin based on pysnmp).

### Redfish (`redfish`): M2, M3

`config`: `base_url` (required), `username` (read-only account), `password_env` (name of the
environment variable with the password), `verify_tls` (true, false or a CA bundle path),
`timeout_s`.

`source_ref`: the Redfish path of the resource, for example

| Device | Example path |
|---|---|
| server (BMC) | `/redfish/v1/Chassis/1/EnvironmentMetrics` (EnergykWh, PowerWatts) |
| server, older firmware | `/redfish/v1/Chassis/1/Power` (PowerControl, power only: estimated) |
| sensor resource | `/redfish/v1/Chassis/1/Sensors/EnergykWh` (Reading, ReadingUnits kW.h) |
| rack PDU | `/redfish/v1/PowerEquipment/RackPDUs/1/Mains/AC1` |

The adapter reads `EnergykWh`, `PowerWatts`, a sensor `Reading` with units `kW.h` or `W`, or
the deprecated `PowerControl`. Appendix F of the article describes the resource tree,
counter resets and vendor differences. Validate your BMC with the DMTF Redfish Service
Validator before trusting the numbers.

### NVIDIA DCGM exporter (`dcgm`): M4

`config`: `url` (required, for example `http://dcgm-exporter.gpu-operator:9400/metrics`),
`assign_from_label` (optional: `pod` or `namespace`), `deployment_map` (regex to
deployment id), `timeout_s`.

`source_ref` (or `gpu_uuid` of the meter): the GPU UUID. The adapter reads
`DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION` (mJ since driver load, the counter) and
`DCGM_FI_DEV_POWER_USAGE` (W). Enable the energy field in the exporter's counter CSV if it
is missing.

With Kubernetes support the exporter labels each GPU with the pod and namespace using it.
With `assign_from_label: pod` and a map such as
`{"^llm70b-fp8": "llm70b-fp8", "^slm8b-": "slm8b-fp8"}` the collector keeps the table
`gpu_assignment` up to date automatically: which GPU served which deployment, from when to
when. Without it, maintain assignments through `POST /api/v1/registry/gpu_assignment`.

### Simulator (`sim`)

Reads the built-in model of the article's sample rack in-process. `source_ref` names a
profile: `facility`, `feed:A`, `pdu:A`, `outlet:tor`, `node:r07-gpu01`, `gpu:<uuid>`,
`heat:rdhx`. The separate `ctm simulator` service speaks the real protocols (Redfish :8081,
DCGM :9400, Modbus TCP :5020, SNMP :1161/udp), so you can test the real adapters without
hardware: `docker compose` does exactly that.

## 5. Secrets

Passwords and communities never go into the database. Put them into environment variables
of the collector: with Docker Compose in a `.env` file, with Helm in a Secret named in
`collector.extraEnvFromSecret`:

```bash
kubectl create secret generic ctm-meter-credentials \
  --from-literal=BMC_PASSWORD='...' --from-literal=CTM_SNMP_COMMUNITY='...'
helm upgrade ctm deploy/helm/cost-per-token-meter --reuse-values \
  --set collector.extraEnvFromSecret=ctm-meter-credentials
```

and reference them with `"password_env": "BMC_PASSWORD"` in the adapter config.

## 6. Check

- *Meters & adapters*: status `ok`, a recent *last reading*, an *owner*, no error.
- Click a meter: the hourly energy must look plausible (a 10 kW server: about 10 kWh per hour).
- Dashboard after the next full hour: meter gap and PUE plausible, coverage near 100 %.
- Compare the counter on the device display with the sum in the application for one day.

What the collector does with counters, resets and gaps is described in
[architecture.md, section 3.1](architecture.md#31-counters-not-power-samples).

## 7. Write your own adapter

Everything that can deliver an energy counter or a power value can be an adapter: OPC UA,
BACnet, M-Bus, a vendor REST API, a CSV drop from a DCIM. The interface:

```python
# my_company_ctm/opcua_adapter.py
import datetime as dt
from ctm.adapters.base import AdapterError, MeterAdapter, Sample, register

@register
class OpcUaAdapter(MeterAdapter):
    type = "opcua"
    description = "OPC UA server of the building management system"
    meter_points = ("M1", "M6")
    config_doc = {"endpoint": "opc.tcp://bms:4840 (required)", "username": "read-only user",
                  "password_env": "env var with the password"}

    def __init__(self, adapter_id, config, meters):
        super().__init__(adapter_id, config, meters)
        if not self.config.get("endpoint"):
            raise AdapterError("endpoint missing")
        # open the connection here

    def read(self, now: dt.datetime) -> list[Sample]:
        out = []
        for m in self.meters:                      # rows of table meter for this adapter
            node_id = m["source_ref"]              # e.g. "ns=2;s=Switchboard1.EnergyTotal"
            kwh = ...                              # read the counter, convert to kWh
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=kwh, power_w=None))
        return out

    def close(self):
        pass                                       # close the connection
```

Rules:

1. Return a **cumulative counter in kWh** if the device has one; power alone gives only
   `estimated` intervals.
2. Raise an exception if the device cannot be read. The collector records the error, keeps
   the other adapters running and fills the gap with a flagged interval later. Never return
   zeros for a failed read.
3. Do not keep state that matters between reads: the last counter is stored by the
   collector in the database, so another replica can continue.
4. Put the class in its own Python package and register it under the entry point group
   `ctm.adapters`:

```toml
# pyproject.toml of your package
[project.entry-points."ctm.adapters"]
opcua = "my_company_ctm.opcua_adapter"
```

Install the package into the image (`FROM ghcr.io/<owner>/cost-per-token-meter` plus
`pip install my-company-ctm`). The collector loads it at start; the new type appears under
*Available adapter types*. Unit-test the parsing like `tests/test_units.py` does for
Redfish, DCGM, Modbus and SNMP.
