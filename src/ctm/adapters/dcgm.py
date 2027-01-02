"""NVIDIA DCGM exporter adapter for M4 (energy per GPU).

Scrapes the Prometheus endpoint of dcgm-exporter and reads
  DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION  (counter, millijoules since driver load)
  DCGM_FI_DEV_POWER_USAGE               (W)
The meter's gpu_uuid (or source_ref) selects the series by its UUID label.
With Kubernetes support the exporter adds pod/namespace labels; with
`assign_from_label` the collector keeps gpu_assignment up to date from them.
"""
from __future__ import annotations

import datetime as dt
import re

import httpx

from .base import AdapterError, MeterAdapter, Sample, register

_LINE = re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{(.*)\})?\s+([-+0-9.eE]+|NaN)')
_LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def parse_prometheus(text: str) -> list[tuple[str, dict, float]]:
    out = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if m:
            labels = dict(_LABEL.findall(m.group(3) or ""))
            try:
                out.append((m.group(1), labels, float(m.group(4))))
            except ValueError:
                continue
    return out


@register
class DcgmAdapter(MeterAdapter):
    type = "dcgm"
    description = "NVIDIA DCGM exporter (Prometheus text format)"
    meter_points = ("M4",)
    config_doc = {
        "url": "http://dcgm-exporter:9400/metrics (required)",
        "assign_from_label": "label that names the deployment, e.g. 'namespace' or 'pod' (optional)",
        "deployment_map": "regex -> deployment_id for that label, e.g. {'^llm70b-.*': 'llm70b-fp8'}",
    }

    def __init__(self, adapter_id, config, meters):
        super().__init__(adapter_id, config, meters)
        if not self.config.get("url"):
            raise AdapterError("dcgm adapter needs url")
        self.client = httpx.Client(timeout=float(self.config.get("timeout_s", 5)))

    def read(self, now: dt.datetime) -> list[Sample]:
        r = self.client.get(self.config["url"])
        r.raise_for_status()
        series = parse_prometheus(r.text)
        energy, power, labels = {}, {}, {}
        for name, lab, val in series:
            uuid = lab.get("UUID") or lab.get("uuid")
            if not uuid:
                continue
            if name == "DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION":
                energy[uuid] = val / 3.6e9   # mJ -> kWh
                labels[uuid] = lab
            elif name == "DCGM_FI_DEV_POWER_USAGE":
                power[uuid] = val
        out = []
        for m in self.meters:
            uuid = m.get("gpu_uuid") or m.get("source_ref")
            if uuid not in energy and uuid not in power:
                continue  # missing GPU: the coverage check reports it
            lab = labels.get(uuid, {})
            hint = {}
            key = self.config.get("assign_from_label")
            if key and lab.get(key):
                for pattern, dep in (self.config.get("deployment_map") or {}).items():
                    if re.search(pattern, lab[key]):
                        hint = {"deployment_id": dep, "pod": lab.get("pod"), "namespace": lab.get("namespace")}
                        break
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=energy.get(uuid), power_w=power.get(uuid),
                              labels=hint))
        return out

    def close(self):
        self.client.close()
