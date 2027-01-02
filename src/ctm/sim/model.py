"""Physical model of the sample rack of the article (workbook v1.5), used by all simulators.

The hourly kWh values of the workbook become hour-of-day power profiles. Each
simulated device adds a small sine wave so that the readings look alive. Energy
counters are computed analytically (integral of the power since 2026-01-01), so
a simulator restart never produces a jump and every replica sees the same values.
Over one hour the simulated energy matches the workbook sample within a fraction
of a percent; the dashboard therefore shows about 2.04 and 0.38 J per useful EOT.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import pathlib
from dataclasses import dataclass

EPOCH = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
SAMPLE = json.loads((pathlib.Path(__file__).parent / "sample_day.json").read_text())

# ---------------------------------------------------------------- topology
SITE = {"site_id": "FRA1", "name": "Sample site Frankfurt", "country": "DE", "grid_zone": "DE-LU"}
RACK = {"rack_id": "FRA1-H2-R07", "site_id": "FRA1", "room": "H2", "contracted_kw": 50, "cost_center": "AI-PLATFORM"}
NODES = [{"node_id": f"r07-gpu0{i}", "deployment": "A" if i <= 3 else "B"} for i in range(1, 5)]
DEPLOYMENTS = {
    "A": {"deployment_id": "llm70b-fp8", "model_name": "Large model 70B dense FP8", "params_billion": 70,
          "precision": "FP8", "engine": "vLLM", "parallelism": "TP8 x 3 replicas", "tier": "T3", "kind": "llm"},
    "B": {"deployment_id": "slm8b-fp8", "model_name": "Small model 8B FP8", "params_billion": 8,
          "precision": "FP8", "engine": "vLLM", "parallelism": "TP1 x 8 replicas", "tier": "T2", "kind": "slm"},
}
TENANTS = {"Engineering": "engineering", "Customer Service": "customer-service", "Finance": "finance"}
APPS = {"Coding agent": "coding-agent", "Customer chatbot": "customer-chatbot", "Document batch": "document-batch",
        "Intent router": "intent-router", "Email triage": "email-triage"}


def gpu_uuid(node_idx: int, slot: int) -> str:
    return f"GPU-r07-0{node_idx}-{slot}"


# ---------------------------------------------------------------- profiles (kW per hour of day)
_R = SAMPLE["rack"]


def _col(name, div=1.0, mul=1.0):
    return [float(h[name]) / div * mul for h in _R]


PROFILES: dict[str, list[float]] = {
    "pdu:A": _col("rack_kwh", 2), "pdu:B": _col("rack_kwh", 2),
    "feed:A": _col("rack_kwh", 2, 1.004), "feed:B": _col("rack_kwh", 2, 1.004),
    "outlet:tor": [0.45] * 24, "outlet:mgmt": [0.08] * 24,
    "facility": _col("rack_kwh", 1, 1.30),
    "heat:rdhx": _col("rack_kwh", 1, 0.85),
}
for n in range(1, 5):
    PROFILES[f"node:r07-gpu0{n}"] = _col("node_a", 3) if n <= 3 else _col("node_b")
    for s in range(8):
        PROFILES[f"gpu:{gpu_uuid(n, s)}"] = _col("gpu_a", 24) if n <= 3 else _col("gpu_b", 8)
PEAK_KW = [float(h["peak_kw"]) for h in _R]


@dataclass(frozen=True)
class Wave:
    amp_kw: float
    period_h: float
    phase: float


def _wave(key: str, frac: float) -> Wave:
    h = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    mean = sum(PROFILES[key]) / 24
    return Wave(amp_kw=mean * frac, period_h=(300 + h % 300) / 3600, phase=(h % 6283) / 1000)


WAVES = {k: _wave(k, 0.06 if k.startswith("gpu:") else 0.03) for k in PROFILES}
DAY_KWH = {k: sum(v) for k, v in PROFILES.items()}
OFFSET = {k: 1000 + int(hashlib.sha256(k.encode()).hexdigest()[:4], 16) % 9000 for k in PROFILES}


def _hours(t: dt.datetime) -> float:
    return (t - EPOCH).total_seconds() / 3600


def power_kw(key: str, t: dt.datetime) -> float:
    prof, w = PROFILES[key], WAVES[key]
    x = _hours(t)
    return prof[t.hour] + w.amp_kw * math.sin(2 * math.pi * x / w.period_h + w.phase)


def counter_kwh(key: str, t: dt.datetime) -> float:
    """Cumulative energy counter: integral of power_kw from EPOCH to t, plus a fixed offset."""
    prof, w = PROFILES[key], WAVES[key]
    x = _hours(t)
    days = math.floor(x / 24)
    rest = x - days * 24
    h = int(rest)
    base = days * DAY_KWH[key] + sum(prof[:h]) + prof[h] * (rest - h)
    wave = w.amp_kw * w.period_h / (2 * math.pi) * (math.cos(w.phase) - math.cos(2 * math.pi * x / w.period_h + w.phase))
    return OFFSET[key] + base + wave


# ---------------------------------------------------------------- usage (M5)
def usage_minute(t: dt.datetime, minutes: int = 1) -> list[dict]:
    """Aggregated gateway records for [t, t + minutes): one per deployment and tool."""
    out = []
    rows = [r for r in SAMPLE["usage"] if r["hour"] == t.hour]
    m = int(_hours(t) * 60)
    for i, r in enumerate(rows):
        f = minutes / 60 * (1 + 0.05 * math.sin(2 * math.pi * m / 17 + i))
        rec = {k: int(round(float(r[k]) * f)) for k in ("input", "cache_write", "cache_read", "output", "reasoning",
                                                          "requests", "failed")}
        rec["failed"] = min(rec["failed"], rec["requests"])
        rec.update(deployment_id=DEPLOYMENTS[r["dep"]]["deployment_id"], tenant_id=TENANTS[r["tenant"]],
                   app_id=APPS[r["app"]], api_key_id=r["key"], ts_start=t, ts_end=t + dt.timedelta(minutes=minutes),
                   route_tier=DEPLOYMENTS[r["dep"]]["tier"])
        out.append(rec)
    return out
