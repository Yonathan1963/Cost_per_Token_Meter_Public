"""In-process simulator for any meter point (M1, M2a, M2, M3, M4, M6).

source_ref of each meter names a profile of the sample rack model, e.g.
'pdu:A', 'feed:B', 'node:r07-gpu01', 'gpu:GPU-r07-01-0', 'facility', 'heat:rdhx'.
"""
from __future__ import annotations

import datetime as dt

from ..sim import model
from .base import AdapterError, MeterAdapter, Sample, register


@register
class SimulatedAdapter(MeterAdapter):
    type = "sim"
    description = "Simulated meters of the article's sample rack (no hardware needed)"
    meter_points = ("M1", "M2a", "M2", "M3", "M4", "M6")
    config_doc = {"(none)": "source_ref of each meter names a profile, e.g. pdu:A, node:r07-gpu01, gpu:GPU-r07-01-0"}

    def read(self, now: dt.datetime) -> list[Sample]:
        out = []
        for m in self.meters:
            ref = m.get("source_ref")
            if ref not in model.PROFILES:
                raise AdapterError(f"meter {m['meter_id']}: unknown simulator profile {ref!r}")
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=model.counter_kwh(ref, now),
                              power_w=model.power_kw(ref, now) * 1000))
        return out
