"""Data quality: meter gap, coverage and the facility check (FR-03, FR-04, NFR-03)."""
from __future__ import annotations

import datetime as dt

from .parameters import Resolver


def daily(cur, day: dt.date) -> dict:
    t0 = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
    t1 = t0 + dt.timedelta(days=1)
    res = Resolver.load(cur)
    gap_max = res.get("quality.meter_gap_max", t0)
    cov_min = res.get("quality.coverage_min", t0)

    # meter gap per rack: share of rack energy not explained by node meters (Rack_Energy!C32)
    cur.execute("""
        SELECT m.rack_id AS rack_id,
               sum(mr.energy_kwh) FILTER (WHERE m.level = 'rack') AS rack_kwh
        FROM meter_reading mr JOIN meter m USING (meter_id)
        WHERE m.level = 'rack' AND mr.ts_start >= %(t0)s AND mr.ts_start < %(t1)s GROUP BY 1""", {"t0": t0, "t1": t1})
    rack_kwh = {r["rack_id"]: float(r["rack_kwh"] or 0) for r in cur.fetchall()}
    cur.execute("""
        SELECT n.rack_id, sum(mr.energy_kwh) AS node_kwh
        FROM meter_reading mr JOIN meter m USING (meter_id) JOIN node n ON n.node_id = m.node_id
        WHERE m.level = 'node' AND mr.ts_start >= %(t0)s AND mr.ts_start < %(t1)s GROUP BY 1""", {"t0": t0, "t1": t1})
    node_kwh = {r["rack_id"]: float(r["node_kwh"] or 0) for r in cur.fetchall()}
    gaps = []
    for rack, rk in sorted(rack_kwh.items()):
        nk = node_kwh.get(rack, 0.0)
        gap = 1 - nk / rk if rk else None
        gaps.append({"rack_id": rack, "rack_kwh": rk, "node_kwh": nk, "gap_ratio": gap})
        if gap is not None and gap > gap_max:
            _alert(cur, "meter_gap", "warning", rack, day,
                   f"Meter gap {gap:.1%} on rack {rack} above {gap_max:.0%}: a meter is missing or drifting")

    # coverage: share of hours with at least one measured reading, per meter
    cur.execute("""
        SELECT m.meter_id, m.meter_point,
               count(DISTINCT date_trunc('hour', mr.ts_start)) FILTER (WHERE mr.quality = 'measured') AS measured_h,
               count(*) FILTER (WHERE mr.quality <> 'measured') AS flagged
        FROM meter m LEFT JOIN meter_reading mr ON mr.meter_id = m.meter_id
             AND mr.ts_start >= %(t0)s AND mr.ts_start < %(t1)s
        WHERE m.adapter_id IS NOT NULL AND (m.valid_to IS NULL OR m.valid_to > %(t0)s)
        GROUP BY 1, 2""", {"t0": t0, "t1": t1})
    coverage = []
    hours = 24
    now = dt.datetime.now(dt.timezone.utc)
    if t1 > now:
        hours = max(1, int((now - t0).total_seconds() // 3600))
    for r in cur.fetchall():
        cov = min(1.0, (r["measured_h"] or 0) / hours)
        coverage.append({"meter_id": r["meter_id"], "meter_point": r["meter_point"], "coverage": cov,
                         "flagged_intervals": r["flagged"]})
    low = [c for c in coverage if c["coverage"] < cov_min]
    if low and coverage:
        _alert(cur, "coverage", "warning", "meters", day,
               f"{len(low)} of {len(coverage)} meters below {cov_min:.1%} hourly coverage")

    # facility check: facility meter vs sum of racks (implied PUE)
    cur.execute("""SELECT site_id, avg(pue) AS pue, min(pue) AS pmin, max(pue) AS pmax FROM pue_reading
                   WHERE ts_start >= %s AND ts_start < %s GROUP BY 1""", (t0, t1))
    pue = [dict(r) for r in cur.fetchall()]
    for p in pue:
        if p["pmin"] is not None and (float(p["pmin"]) < 1.0 or float(p["pmax"]) > 3.0):
            _alert(cur, "facility_gap", "critical", p["site_id"], day,
                   f"Implied PUE {p['pmin']}..{p['pmax']} at site {p['site_id']} is implausible")
    return {"day": day.isoformat(), "meter_gap": gaps, "coverage": coverage, "pue": pue,
            "thresholds": {"meter_gap_max": gap_max, "coverage_min": cov_min}}


def _alert(cur, kind, severity, entity, day, message):
    cur.execute("""INSERT INTO alert (kind, severity, entity, day, message) VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (kind, entity, day) DO UPDATE SET message = EXCLUDED.message, ts = now()""",
                (kind, severity, entity, day, message))
