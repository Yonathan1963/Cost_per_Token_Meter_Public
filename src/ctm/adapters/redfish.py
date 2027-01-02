"""DMTF Redfish adapter for M2 (rack PDUs, power shelves) and M3 (BMCs of servers and trays).

source_ref of each meter is a Redfish resource path, for example
  /redfish/v1/Chassis/1/EnvironmentMetrics                       (node, EnergykWh + PowerWatts)
  /redfish/v1/PowerEquipment/RackPDUs/1/Mains/AC1                (PDU inlet)
  /redfish/v1/PowerEquipment/RackPDUs/1/Outlets/A1               (PDU outlet)
  /redfish/v1/Chassis/1/PowerSubsystem/PowerSupplies/1/Metrics   (power shelf PSU)
  /redfish/v1/Chassis/1/Sensors/EnergyConsumed                   (a Sensor with ReadingUnits kW.h)
Older firmware with only /Chassis/{id}/Power (PowerConsumedWatts) gives power but
no counter: the collector integrates it and flags the interval 'estimated'.
See Appendix F of the article.
"""
from __future__ import annotations

import datetime as dt
import os

import httpx

from .base import AdapterError, MeterAdapter, Sample, register


def _reading(obj):
    if isinstance(obj, dict):
        return obj.get("Reading")
    if isinstance(obj, (int, float)):
        return obj
    return None


def parse_resource(doc: dict) -> tuple[float | None, float | None]:
    """Return (energy kWh counter, power W) from a Redfish resource."""
    energy = power = None
    if "EnergykWh" in doc:
        energy = _reading(doc["EnergykWh"])
    if "PowerWatts" in doc:
        power = _reading(doc["PowerWatts"])
    if energy is None and doc.get("ReadingUnits") in ("kW.h", "kWh") and "Reading" in doc:
        energy = doc["Reading"]
    if power is None and doc.get("ReadingUnits") == "W" and "Reading" in doc:
        power = doc["Reading"]
    if power is None and "PowerControl" in doc:  # deprecated Power resource
        pc = doc["PowerControl"]
        if isinstance(pc, list) and pc:
            power = pc[0].get("PowerConsumedWatts")
    return (float(energy) if energy is not None else None, float(power) if power is not None else None)


@register
class RedfishAdapter(MeterAdapter):
    type = "redfish"
    description = "DMTF Redfish (BMCs, rack PDUs, power shelves) over HTTPS"
    meter_points = ("M2", "M3")
    config_doc = {
        "base_url": "https://bmc-or-pdu.example (required)",
        "username": "read-only account",
        "password_env": "name of the environment variable that holds the password",
        "verify_tls": "true/false or path to a CA bundle (default true)",
        "timeout_s": "HTTP timeout (default 5)",
    }

    def __init__(self, adapter_id, config, meters):
        super().__init__(adapter_id, config, meters)
        if not self.config.get("base_url"):
            raise AdapterError("redfish adapter needs base_url")
        auth = None
        if self.config.get("username"):
            auth = (self.config["username"], os.getenv(self.config.get("password_env", ""), ""))
        verify = self.config.get("verify_tls", True)
        self.client = httpx.Client(base_url=self.config["base_url"].rstrip("/"), auth=auth, verify=verify,
                                   timeout=float(self.config.get("timeout_s", 5)),
                                   headers={"Accept": "application/json", "OData-Version": "4.0"})

    def read(self, now: dt.datetime) -> list[Sample]:
        out = []
        for m in self.meters:
            r = self.client.get(m["source_ref"])
            r.raise_for_status()
            energy, power = parse_resource(r.json())
            if energy is None and power is None:
                raise AdapterError(f"{m['source_ref']}: no EnergykWh, PowerWatts or Reading")
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=energy, power_w=power))
        return out

    def close(self):
        self.client.close()
