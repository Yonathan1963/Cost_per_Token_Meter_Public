"""Hourly energy allocation: from the rack meter to the deployment.

The arithmetic is the sheet "Allocation" of the companion workbook, generalized
to any number of racks, nodes, GPUs and deployments:

    GPU kWh (M4, per GPU, mapped to a deployment by gpu_assignment)
  + node overhead (M3 node kWh - GPU kWh of the node, shared by GPU kWh)
  + share of the rack pool (rack meter M2/M2a - allocated node energy, shared by node energy)
  = IT kWh;  x PUE (measured from M1, else parameter) = facility kWh

Invariant (NFR-01): the IT kWh allocated in an hour equals the measured rack kWh.
Useful EOT come from the billing basis (M5, see usage_basis); a deployment that runs on several
racks gets its useful EOT split by its IT kWh per rack.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from collections import defaultdict

from . import usage_basis
from .parameters import Resolver

log = logging.getLogger("ctm.allocation")
HOUR = dt.timedelta(hours=1)

_ENERGY_SQL = """
WITH hours AS (
    SELECT generate_series(%(start)s::timestamptz, %(end)s::timestamptz - interval '1 hour', interval '1 hour') AS h
),
gpu_e AS (
    SELECT date_trunc('hour', mr.ts_start) AS h, g.node_id, n.rack_id, ga.deployment_id, sum(mr.energy_kwh) AS kwh
    FROM meter_reading mr
    JOIN meter m ON m.meter_id = mr.meter_id AND m.level = 'gpu' AND m.quantity = 'electric'
    JOIN gpu g   ON g.gpu_uuid = m.gpu_uuid
    JOIN node n  ON n.node_id = g.node_id
    LEFT JOIN gpu_assignment ga ON ga.gpu_uuid = g.gpu_uuid AND ga.ts_start <= mr.ts_start
                               AND (ga.ts_end IS NULL OR mr.ts_start < ga.ts_end)
    WHERE mr.ts_start >= %(start)s AND mr.ts_start < %(end)s
    GROUP BY 1, 2, 3, 4
),
node_gpu AS (
    SELECT h, node_id, rack_id, sum(kwh) AS gpu_total FROM gpu_e GROUP BY 1, 2, 3
),
node_meter AS (
    SELECT date_trunc('hour', mr.ts_start) AS h, m.node_id, n.rack_id, sum(mr.energy_kwh) AS kwh
    FROM meter_reading mr
    JOIN meter m ON m.meter_id = mr.meter_id AND m.level = 'node' AND m.quantity = 'electric'
    JOIN node n  ON n.node_id = m.node_id
    WHERE mr.ts_start >= %(start)s AND mr.ts_start < %(end)s
    GROUP BY 1, 2, 3
),
nodes AS (
    SELECT coalesce(nm.h, ng.h) AS h, coalesce(nm.node_id, ng.node_id) AS node_id,
           coalesce(nm.rack_id, ng.rack_id) AS rack_id,
           coalesce(nm.kwh, ng.gpu_total) AS node_kwh, coalesce(ng.gpu_total, 0) AS gpu_total
    FROM node_meter nm FULL JOIN node_gpu ng ON ng.h = nm.h AND ng.node_id = nm.node_id
),
node_assign AS (
    SELECT hours.h, g.node_id, ga.deployment_id, count(*)::numeric AS cnt
    FROM hours
    JOIN gpu_assignment ga ON ga.ts_start < hours.h + interval '1 hour' AND (ga.ts_end IS NULL OR ga.ts_end > hours.h)
    JOIN gpu g ON g.gpu_uuid = ga.gpu_uuid
    GROUP BY 1, 2, 3
),
shares AS (
    -- share of the node overhead per deployment: by GPU kWh, or by assigned GPUs if no GPU meter
    SELECT nd.h, nd.node_id, ge.deployment_id, ge.kwh / nd.gpu_total AS share
    FROM nodes nd JOIN gpu_e ge ON ge.h = nd.h AND ge.node_id = nd.node_id AND ge.deployment_id IS NOT NULL
    WHERE nd.gpu_total > 0
    UNION ALL
    SELECT nd.h, nd.node_id, na.deployment_id, na.cnt / sum(na.cnt) OVER (PARTITION BY nd.h, nd.node_id)
    FROM nodes nd JOIN node_assign na ON na.h = nd.h AND na.node_id = nd.node_id
    WHERE nd.gpu_total = 0
),
node_dep AS (
    SELECT nd.h, nd.rack_id, s.deployment_id,
           sum(coalesce(ge.kwh, 0))                                      AS gpu_kwh,
           sum(greatest(nd.node_kwh - nd.gpu_total, 0) * s.share)        AS overhead_kwh
    FROM nodes nd
    JOIN shares s ON s.h = nd.h AND s.node_id = nd.node_id
    LEFT JOIN gpu_e ge ON ge.h = nd.h AND ge.node_id = nd.node_id AND ge.deployment_id = s.deployment_id
    GROUP BY 1, 2, 3
),
rack_e AS (
    SELECT date_trunc('hour', mr.ts_start) AS h, m.rack_id,
           sum(mr.energy_kwh) FILTER (WHERE m.level = 'rack')        AS rack_kwh,
           sum(mr.energy_kwh) FILTER (WHERE m.level = 'busway')      AS feed_kwh,
           sum(mr.energy_kwh) FILTER (WHERE m.level = 'power_shelf') AS shelf_kwh
    FROM meter_reading mr
    JOIN meter m ON m.meter_id = mr.meter_id AND m.quantity = 'electric'
                AND m.level IN ('rack', 'busway', 'power_shelf') AND m.rack_id IS NOT NULL
    WHERE mr.ts_start >= %(start)s AND mr.ts_start < %(end)s
    GROUP BY 1, 2
),
node_sum AS (
    SELECT h, rack_id, sum(node_kwh) AS node_kwh FROM nodes GROUP BY 1, 2
)
SELECT nd.h, nd.rack_id, r.site_id, nd.deployment_id, nd.gpu_kwh, nd.overhead_kwh,
       coalesce(re.rack_kwh, re.feed_kwh, re.shelf_kwh, ns.node_kwh) AS rack_total
FROM node_dep nd
JOIN rack r ON r.rack_id = nd.rack_id
LEFT JOIN rack_e re  ON re.h = nd.h AND re.rack_id = nd.rack_id
LEFT JOIN node_sum ns ON ns.h = nd.h AND ns.rack_id = nd.rack_id
ORDER BY 1, 2, 4
"""

_EOT_SQL = """
SELECT deployment_id, date_trunc('hour', ts_start) AS h, sum(useful_eot) AS useful_eot
FROM v_billable_usage_eot
WHERE ts_start >= %(start)s AND ts_start < %(end)s
GROUP BY 1, 2
"""


def floor_hour(t: dt.datetime) -> dt.datetime:
    return t.replace(minute=0, second=0, microsecond=0)


def compute_pue(cur, start: dt.datetime, end: dt.datetime) -> int:
    """Measured PUE per site and hour = facility meter (M1) / sum of rack meters of that site."""
    cur.execute("""
        WITH fac AS (
            SELECT m.site_id, date_trunc('hour', mr.ts_start) AS h, sum(mr.energy_kwh) AS kwh
            FROM meter_reading mr JOIN meter m USING (meter_id)
            WHERE m.level = 'facility' AND m.quantity = 'electric'
              AND mr.ts_start >= %(start)s AND mr.ts_start < %(end)s
            GROUP BY 1, 2),
        it AS (
            SELECT r.site_id, date_trunc('hour', mr.ts_start) AS h, sum(mr.energy_kwh) AS kwh
            FROM meter_reading mr JOIN meter m USING (meter_id) JOIN rack r ON r.rack_id = m.rack_id
            WHERE m.level = 'rack' AND m.quantity = 'electric'
              AND mr.ts_start >= %(start)s AND mr.ts_start < %(end)s
            GROUP BY 1, 2)
        INSERT INTO pue_reading (site_id, ts_start, pue)
        SELECT fac.site_id, fac.h, round(fac.kwh / it.kwh, 3)
        FROM fac JOIN it USING (site_id, h)
        WHERE it.kwh > 0 AND fac.kwh / it.kwh BETWEEN 1 AND 5
        ON CONFLICT (site_id, ts_start) DO UPDATE SET pue = EXCLUDED.pue
    """, {"start": start, "end": end})
    return cur.rowcount


def ensure_current(cur, start: dt.datetime, end: dt.datetime, *, actor: str) -> None:
    """Bring the billing basis up to date, and the energy shares with it if the basis changed since."""
    usage_basis.resolve(cur, start, end)
    if usage_basis.allocation_is_stale(cur, start, end):
        allocate(cur, start, end, actor=actor)


def catch_up(cur, before: dt.datetime, *, actor: str, limit: int = 48) -> dict:
    """Judge older hours whose evidence changed: late usage, a new policy, a confirmation."""
    cur.execute("SELECT DISTINCT hour FROM usage_change WHERE hour < %s ORDER BY hour DESC LIMIT %s", (before, limit))
    hours = [r["hour"] for r in cur.fetchall()]
    for h in hours:
        allocate(cur, h, h + HOUR, actor=actor)
    return {"hours": len(hours)}


def allocate(cur, start: dt.datetime, end: dt.datetime, *, actor: str = "worker") -> dict:
    """Recompute deployment_energy for all hours in [start, end). Idempotent and reproducible."""
    start, end = floor_hour(start), floor_hour(end)
    if end <= start:
        end = start + HOUR
    params = {"start": start, "end": end}
    basis = usage_basis.resolve(cur, start, end)
    cur.execute("INSERT INTO job_run (job, params, actor) VALUES ('allocate', %s, %s) RETURNING run_id",
                (json.dumps({"start": start.isoformat(), "end": end.isoformat()}), actor))
    run_id = cur.fetchone()["run_id"]

    pue_rows = compute_pue(cur, start, end)
    resolver = Resolver.load(cur)
    cur.execute("SELECT site_id, ts_start, pue FROM pue_reading WHERE ts_start >= %(start)s AND ts_start < %(end)s", params)
    measured_pue = {(r["site_id"], r["ts_start"]): float(r["pue"]) for r in cur.fetchall()}

    cur.execute(_ENERGY_SQL, params)
    rows = cur.fetchall()
    cur.execute(_EOT_SQL, params)
    eot = {(r["deployment_id"], r["h"]): float(r["useful_eot"] or 0) for r in cur.fetchall()}

    # residual pool per rack-hour, shared by allocated node energy
    node_dep_sum: dict[tuple, float] = defaultdict(float)
    for r in rows:
        node_dep_sum[(r["h"], r["rack_id"])] += float(r["gpu_kwh"] or 0) + float(r["overhead_kwh"] or 0)

    out = []
    it_by_dep_hour: dict[tuple, float] = defaultdict(float)
    for r in rows:
        gpu, ovh = float(r["gpu_kwh"] or 0), float(r["overhead_kwh"] or 0)
        key = (r["h"], r["rack_id"])
        total_nodes = node_dep_sum[key]
        pool = float(r["rack_total"] or total_nodes) - total_nodes
        residual = pool * (gpu + ovh) / total_nodes if total_nodes > 0 else 0.0
        it = gpu + ovh + residual
        pue = measured_pue.get((r["site_id"], r["h"])) or resolver.get(
            "facility.pue", r["h"], rack=r["rack_id"], site=r["site_id"])
        out.append([r["deployment_id"], r["rack_id"], r["h"], gpu, ovh, residual, it, it * pue])
        it_by_dep_hour[(r["deployment_id"], r["h"])] += it

    for o in out:
        dep, h, it = o[0], o[2], o[6]
        total_it = it_by_dep_hour[(dep, h)]
        o.append(eot.get((dep, h), 0.0) * (it / total_it if total_it > 0 else 0.0))

    cur.execute("DELETE FROM deployment_energy WHERE ts_start >= %(start)s AND ts_start < %(end)s", params)
    if out:
        cur.executemany("""INSERT INTO deployment_energy (deployment_id, rack_id, ts_start, gpu_kwh, node_overhead_kwh,
                                                          residual_kwh, it_kwh, facility_kwh, useful_eot)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        [[o[0], o[1], o[2], round(o[3], 6), round(o[4], 6), round(o[5], 6), round(o[6], 6),
                          round(o[7], 6), round(o[8], 2)] for o in out])
    result = {"rows": len(out), "hours": int((end - start) / HOUR), "pue_hours_measured": pue_rows,
              "it_kwh": round(sum(o[6] for o in out), 4), "facility_kwh": round(sum(o[7] for o in out), 4),
              "usage_holds": basis["holds"]}
    cur.execute("UPDATE job_run SET finished = now(), status = 'ok', result = %s WHERE run_id = %s",
                (json.dumps(result), run_id))
    cur.execute("SELECT ctm_audit_append('RECALC', 'deployment_energy', %s::jsonb, %s::jsonb)",
                (json.dumps({"start": start.isoformat(), "end": end.isoformat()}), json.dumps(result)))
    return result
