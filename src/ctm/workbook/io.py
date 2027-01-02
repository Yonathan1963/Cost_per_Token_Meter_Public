"""Import from and export to the companion workbook (Cost_per_Token_Metering_Workbook, v1.0 to v1.5 layout).

Import reads the blue input cells: Parameters (column B), Rack_Energy (B:F, J) and
Token_Usage (A:M), for one sample day, and writes them into the database as a
rack with metered nodes and GPUs. Per-deployment values of the workbook are
spread evenly over the GPUs and servers named in Parameters (8 GPUs per server),
so the allocation reproduces the workbook result to the cent.

Export writes the same blue cells back into a copy of the workbook, so that every
formula of the workbook recalculates the app's numbers when the file is opened in
Excel or LibreOffice (cell-by-cell audit). A flat export with values only is
available for any period and any number of racks.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import math
import pathlib
import re
from collections import defaultdict

import openpyxl

from ..engine import allocation, costing, locks, usage_sources
from ..engine.parameters import CATALOG, Resolver
from ..seed import insert_usage

TEMPLATE_NAMES = ["Cost_per_Token_Metering_Workbook_v1.5.xlsx"]
PARAM_CELLS = {p.cell: p.key for p in CATALOG if p.cell}
PARAM_EXTRA = {"B21": "gpus_a", "B22": "gpus_b"}


class WorkbookError(Exception):
    pass


def template_path() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve()
    for d in (here.parent, here.parents[3] / "workbook-template", pathlib.Path("/app/workbook-template")):
        for n in TEMPLATE_NAMES:
            if (d / n).is_file():
                return d / n
    raise WorkbookError("workbook template not found")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


def _num(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    raise WorkbookError(f"expected a number, found {v!r} (formulas in input cells are not supported)")


def read_inputs(data: bytes) -> dict:
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=False)
    for sheet in ("Parameters", "Rack_Energy", "Token_Usage"):
        if sheet not in wb.sheetnames:
            raise WorkbookError(f"sheet {sheet} missing: not a companion workbook")
    ps = wb["Parameters"]
    params = {key: _num(ps[cell].value) for cell, key in PARAM_CELLS.items()}
    extra = {key: _num(ps[cell].value) for cell, key in PARAM_EXTRA.items()}
    re_ = wb["Rack_Energy"]
    hours = []
    for r in range(5, 29):
        hours.append({"hour": int(_num(re_.cell(r, 1).value)), "rack": _num(re_.cell(r, 2).value),
                      "node_a": _num(re_.cell(r, 3).value), "node_b": _num(re_.cell(r, 4).value),
                      "gpu_a": _num(re_.cell(r, 5).value), "gpu_b": _num(re_.cell(r, 6).value),
                      "peak_kw": _num(re_.cell(r, 10).value)})
    tu = wb["Token_Usage"]
    usage = []
    for r in range(5, tu.max_row + 1):
        a = tu.cell(r, 1).value
        if a is None or isinstance(a, str):
            continue
        dep = str(tu.cell(r, 2).value or "").strip()
        if dep not in ("A", "B"):
            continue
        usage.append({"hour": int(a), "dep": dep, "model": tu.cell(r, 3).value, "tenant": tu.cell(r, 4).value,
                      "app": tu.cell(r, 5).value, "key": tu.cell(r, 6).value,
                      "input": _num(tu.cell(r, 7).value), "cache_write": _num(tu.cell(r, 8).value),
                      "cache_read": _num(tu.cell(r, 9).value), "output": _num(tu.cell(r, 10).value),
                      "reasoning": _num(tu.cell(r, 11).value), "requests": _num(tu.cell(r, 12).value),
                      "failed": _num(tu.cell(r, 13).value)})
    return {"params": params, "extra": extra, "hours": hours, "usage": usage}


def import_workbook(cur, data: bytes, day: dt.date, *, site_id: str = "WORKBOOK", rack_id: str = "WORKBOOK-R1",
                    dep_a: str = "wb-A", dep_b: str = "wb-B", actor: str = "import",
                    credential: str | None = None) -> dict:
    inp = read_inputs(data)
    p = inp["params"]
    t0 = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
    t1 = t0 + dt.timedelta(days=1)
    scope = f"rack:{rack_id}"
    gpus = {"A": int(inp["extra"]["gpus_a"] or 24), "B": int(inp["extra"]["gpus_b"] or 8)}
    deps = {"A": dep_a, "B": dep_b}
    models = {u["dep"]: u["model"] for u in inp["usage"]}

    locks.basis(cur)  # before the first audited write
    cur.execute("INSERT INTO site (site_id, name) VALUES (%s,%s) ON CONFLICT DO NOTHING", (site_id, "Imported from workbook"))
    cur.execute("INSERT INTO rack (rack_id, site_id, contracted_kw) VALUES (%s,%s,%s) ON CONFLICT (rack_id) DO UPDATE "
                "SET contracted_kw = EXCLUDED.contracted_kw", (rack_id, site_id, p["rack.contracted_kw"]))
    for key, value in p.items():
        cur.execute("""INSERT INTO parameter (key, scope, valid_from, value, unit, note) VALUES (%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (key, scope, valid_from) DO NOTHING""",
                    (key, scope, t0, value, next(c.unit for c in CATALOG if c.key == key), "workbook import"))
    # topology: servers of 8 GPUs per deployment
    rack_tag = _slug(rack_id)
    meters_node, meters_gpu = defaultdict(list), defaultdict(list)
    for d in ("A", "B"):
        dep = deps[d]
        cur.execute("""INSERT INTO deployment (deployment_id, model_name, valid_from, tier, kind, description)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (deployment_id) DO NOTHING""",
                    (dep, models.get(d) or f"Deployment {d}", t0, "T3" if d == "A" else "T2",
                     "llm" if d == "A" else "slm", f"Deployment {d} imported from the workbook"))
        cur.execute("""INSERT INTO token_weight (deployment_id, valid_from, w_input, w_cache_write, w_cache_read, w_output,
                                                 w_reasoning, method) VALUES (%s,%s,%s,%s,%s,%s,%s,'workbook import')
                       ON CONFLICT (deployment_id, valid_from) DO UPDATE SET w_input = EXCLUDED.w_input,
                       w_cache_write = EXCLUDED.w_cache_write, w_cache_read = EXCLUDED.w_cache_read,
                       w_output = EXCLUDED.w_output, w_reasoning = EXCLUDED.w_reasoning""",
                    (dep, t0, p["weight.input"], p["weight.cache_write"], p["weight.cache_read"], p["weight.output"],
                     p["weight.reasoning"]))
        servers = max(1, math.ceil(gpus[d] / 8))
        for s in range(servers):
            node = f"{rack_tag}-{d.lower()}{s + 1}"
            cur.execute("""INSERT INTO node (node_id, rack_id, model, gpu_count, purchase_price, in_service)
                           VALUES (%s,%s,'workbook server',8,%s,%s) ON CONFLICT DO NOTHING""",
                        (node, rack_id, p["rack.price_per_server"], day))
            mid = f"wb-{node}-bmc"
            cur.execute("""INSERT INTO meter (meter_id, level, rack_id, node_id, site_id, protocol, name, meter_point, attributes)
                           VALUES (%s,'node',%s,%s,%s,'workbook',%s,'M3','{"source":"workbook"}') ON CONFLICT DO NOTHING""",
                        (mid, rack_id, node, site_id, f"Node {node} (workbook)"))
            meters_node[d].append(mid)
            n_gpu = min(8, gpus[d] - s * 8)
            for g in range(n_gpu):
                u = f"WB-{rack_tag}-{d}{s + 1}-{g}"
                cur.execute("INSERT INTO gpu (gpu_uuid, node_id, slot, model) VALUES (%s,%s,%s,'workbook GPU') ON CONFLICT DO NOTHING",
                            (u, node, g))
                cur.execute("""INSERT INTO gpu_assignment (gpu_uuid, deployment_id, ts_start) VALUES (%s,%s,%s)
                               ON CONFLICT DO NOTHING""", (u, dep, dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)))
                gm = f"wb-m4-{u}"
                cur.execute("""INSERT INTO meter (meter_id, level, rack_id, node_id, gpu_uuid, site_id, protocol, name,
                                                  meter_point, attributes)
                               VALUES (%s,'gpu',%s,%s,%s,%s,'workbook',%s,'M4','{"source":"workbook"}') ON CONFLICT DO NOTHING""",
                            (gm, rack_id, node, u, site_id, f"GPU {u} (workbook)"))
                meters_gpu[d].append(gm)
    rack_meter = f"wb-{rack_tag}-pdu"
    cur.execute("""INSERT INTO meter (meter_id, level, rack_id, site_id, protocol, name, meter_point, attributes)
                   VALUES (%s,'rack',%s,%s,'workbook','Rack PDU A+B (workbook)','M2','{"source":"workbook"}')
                   ON CONFLICT DO NOTHING""", (rack_meter, rack_id, site_id))

    # readings of the day (replace)
    all_meters = [rack_meter] + [m for v in meters_node.values() for m in v] + [m for v in meters_gpu.values() for m in v]
    cur.execute("DELETE FROM meter_reading WHERE meter_id = ANY(%s) AND ts_start >= %s AND ts_start < %s",
                (all_meters, t0, t1))
    rows = []
    for h in inp["hours"]:
        a = t0 + dt.timedelta(hours=h["hour"])
        b = a + dt.timedelta(hours=1)
        rows.append((rack_meter, a, b, h["rack"], h["rack"] * 1000, h["peak_kw"] * 1000 if h["peak_kw"] else None))
        for d, node_col, gpu_col in (("A", "node_a", "gpu_a"), ("B", "node_b", "gpu_b")):
            for m in meters_node[d]:
                v = h[node_col] / len(meters_node[d])
                rows.append((m, a, b, v, v * 1000, None))
            for m in meters_gpu[d]:
                v = h[gpu_col] / len(meters_gpu[d])
                rows.append((m, a, b, v, v * 1000, None))
    cur.executemany("""INSERT INTO meter_reading (meter_id, ts_start, ts_end, energy_kwh, power_w_avg, power_w_max)
                       VALUES (%s,%s,%s,%s,%s,%s)""", [(r[0], r[1], r[2], round(r[3], 6), round(r[4], 2), r[5]) for r in rows])

    # tenants, apps, keys, usage
    cur.execute("DELETE FROM usage_interval WHERE source = 'workbook' AND ts_start >= %s AND ts_start < %s "
                "AND deployment_id = ANY(%s)", (t0, t1, [dep_a, dep_b]))
    for u in inp["usage"]:
        tid, aid, kid = _slug(u["tenant"]), _slug(u["app"]), str(u["key"] or f"key-{_slug(u['app'])}")
        cur.execute("INSERT INTO tenant (tenant_id, name) VALUES (%s,%s) ON CONFLICT DO NOTHING", (tid, u["tenant"]))
        cur.execute("INSERT INTO app (app_id, tenant_id, name) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (aid, tid, u["app"]))
        cur.execute("INSERT INTO api_key (api_key_id, app_id, created) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (kid, aid, t0))
        a = t0 + dt.timedelta(hours=u["hour"])
        insert_usage(cur, {"ts_start": a, "ts_end": a + dt.timedelta(hours=1), "tenant_id": tid, "app_id": aid,
                           "api_key_id": kid, "deployment_id": deps[u["dep"]], "route_tier": None,
                           **{k: int(u[k]) for k in ("input", "cache_write", "cache_read", "output", "reasoning",
                                                       "requests", "failed")}}, "workbook")
        usage_sources.confirm(cur, tid, "workbook", reason="workbook import", credential=credential)
    res = allocation.allocate(cur, t0, t1, actor=actor)
    cur.execute("INSERT INTO job_run (job, status, finished, actor, params, result) VALUES ('import','ok',now(),%s,%s,%s)",
                (actor, json.dumps({"day": day.isoformat(), "rack_id": rack_id}),
                 json.dumps({"meter_rows": len(rows), "usage_rows": len(inp["usage"]), "allocation": res})))
    return {"day": day.isoformat(), "rack_id": rack_id, "deployments": deps, "meter_rows": len(rows),
            "usage_rows": len(inp["usage"]), "allocation": res}


# ------------------------------------------------------------------ export into the workbook layout
def export_template(cur, day: dt.date, rack_id: str, dep_a: str | None = None, dep_b: str | None = None) -> bytes:
    t0 = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
    t1 = t0 + dt.timedelta(days=1)
    cur.execute("SELECT site_id FROM rack WHERE rack_id = %s", (rack_id,))
    row = cur.fetchone()
    if not row:
        raise WorkbookError(f"unknown rack {rack_id}")
    site = row["site_id"]
    cur.execute("""SELECT DISTINCT ga.deployment_id FROM gpu_assignment ga JOIN gpu g USING (gpu_uuid) JOIN node n USING (node_id)
                   WHERE n.rack_id = %s AND ga.ts_start < %s AND (ga.ts_end IS NULL OR ga.ts_end > %s) ORDER BY 1""",
                (rack_id, t1, t0))
    on_rack = [r["deployment_id"] for r in cur.fetchall()]
    deps = [d for d in (dep_a, dep_b) if d] or on_rack
    if len(deps) > 2 or len(on_rack) > 2:
        raise WorkbookError("the workbook layout has two deployments per rack (A and B); use the flat export instead")
    deps = (deps + [None, None])[:2]
    res = Resolver.load(cur)
    wb = openpyxl.load_workbook(template_path())
    ps = wb["Parameters"]
    for cell, key in PARAM_CELLS.items():
        ps[cell] = res.get(key, t0, rack=rack_id, site=site)
    cur.execute("""SELECT ga.deployment_id, count(*) AS n FROM gpu_assignment ga JOIN gpu g USING (gpu_uuid) JOIN node n USING (node_id)
                   WHERE n.rack_id = %s AND ga.ts_start < %s AND (ga.ts_end IS NULL OR ga.ts_end > %s) GROUP BY 1""",
                (rack_id, t1, t0))
    ngpu = {r["deployment_id"]: r["n"] for r in cur.fetchall()}
    ps["B21"], ps["B22"] = ngpu.get(deps[0], 0), ngpu.get(deps[1], 0)
    cur.execute("""SELECT DISTINCT ON (deployment_id) deployment_id, w_output, w_reasoning, w_input, w_cache_write, w_cache_read
                   FROM token_weight WHERE deployment_id = %s AND valid_from <= %s ORDER BY deployment_id, valid_from DESC""",
                (deps[0], t1))
    w = cur.fetchone()
    if w:
        ps["B15"], ps["B16"], ps["B17"], ps["B18"], ps["B19"] = (float(w[k]) for k in (
            "w_output", "w_reasoning", "w_input", "w_cache_write", "w_cache_read"))

    # Rack_Energy: rack meter, node and GPU energy per deployment
    cur.execute("""
        SELECT extract(hour FROM mr.ts_start)::int AS h, m.level, coalesce(ga.deployment_id, nd.dep) AS dep,
               sum(mr.energy_kwh) AS kwh, sum(mr.power_w_max) AS wmax
        FROM meter_reading mr JOIN meter m USING (meter_id)
        LEFT JOIN gpu_assignment ga ON ga.gpu_uuid = m.gpu_uuid AND ga.ts_start <= mr.ts_start
                                   AND (ga.ts_end IS NULL OR ga.ts_end > mr.ts_start)
        LEFT JOIN LATERAL (SELECT min(ga2.deployment_id) AS dep FROM gpu g2 JOIN gpu_assignment ga2 USING (gpu_uuid)
                           WHERE g2.node_id = m.node_id AND ga2.ts_start <= mr.ts_start
                             AND (ga2.ts_end IS NULL OR ga2.ts_end > mr.ts_start)) nd ON m.level = 'node'
        WHERE m.rack_id = %s AND m.level IN ('rack','node','gpu') AND mr.ts_start >= %s AND mr.ts_start < %s
        GROUP BY 1, 2, 3""", (rack_id, t0, t1))
    agg = defaultdict(float)
    peak = defaultdict(float)
    for r in cur.fetchall():
        agg[(r["h"], r["level"], r["dep"] if r["level"] != "rack" else None)] += float(r["kwh"] or 0)
        if r["level"] == "rack" and r["wmax"] is not None:
            peak[r["h"]] = max(peak[r["h"]], float(r["wmax"]) / 1000)
    re_ = wb["Rack_Energy"]
    for h in range(24):
        row = 5 + h
        re_.cell(row, 1, h)
        re_.cell(row, 2, round(agg[(h, "rack", None)], 4))
        re_.cell(row, 3, round(agg[(h, "node", deps[0])], 4))
        re_.cell(row, 4, round(agg[(h, "node", deps[1])], 4))
        re_.cell(row, 5, round(agg[(h, "gpu", deps[0])], 4))
        re_.cell(row, 6, round(agg[(h, "gpu", deps[1])], 4))
        re_.cell(row, 10, round(peak.get(h, agg[(h, "rack", None)]), 3))

    # Token_Usage: one row per hour, deployment, tenant, tool, key
    cur.execute("""SELECT extract(hour FROM u.ts_start)::int AS h, u.deployment_id, d.model_name, t.name AS tenant, a.name AS app,
                          coalesce(u.api_key_id, '') AS key, sum(input_tokens) AS input, sum(cache_write_tokens) AS cw,
                          sum(cache_read_tokens) AS cr, sum(output_tokens) AS output, sum(reasoning_tokens) AS reasoning,
                          sum(requests) AS requests, sum(failed_requests) AS failed
                   FROM billable_usage_interval u JOIN deployment d USING (deployment_id)
                   JOIN tenant t USING (tenant_id) JOIN app a USING (app_id)
                   WHERE u.deployment_id = ANY(%s) AND u.ts_start >= %s AND u.ts_start < %s
                   GROUP BY 1, 2, 3, 4, 5, 6 ORDER BY 1, 2, 4, 5""", ([d for d in deps if d], t0, t1))
    usage = cur.fetchall()
    if len(usage) > 120:
        raise WorkbookError(f"{len(usage)} usage rows for this day; the workbook layout holds 120 (24 hours x 5 tools). "
                            "Use the flat export.")
    tu = wb["Token_Usage"]
    letter = {deps[0]: "A", deps[1]: "B"}
    for i in range(120):
        row = 5 + i
        if i < len(usage):
            u = usage[i]
            vals = [u["h"], letter[u["deployment_id"]], u["model_name"], u["tenant"], u["app"], u["key"], int(u["input"]),
                    int(u["cw"]), int(u["cr"]), int(u["output"]), int(u["reasoning"]), int(u["requests"]), int(u["failed"])]
        else:
            vals = [None, None, None, None, None, None, 0, 0, 0, 0, 0, 0, 0]
        for c, v in enumerate(vals, start=1):
            tu.cell(row, c, v)
    readme = wb["README"]
    readme["A2"] = (f"Exported by Cost per Token Meter for rack {rack_id}, day {day.isoformat()} (UTC). "
                    f"A = {deps[0]}, B = {deps[1]}. Blue cells come from the database; formulas recalculate on open.")
    wb.calculation.fullCalcOnLoad = True
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ flat export (any period, any size)
def export_flat(cur, start: dt.datetime, end: dt.datetime) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def sheet(name, rows, cols=None):
        ws = wb.create_sheet(name)
        if not rows:
            ws.append(cols or ["(no data)"])
            return
        cols = cols or list(rows[0].keys())
        ws.append(cols)
        for r in rows:
            ws.append([_cell(r.get(c)) for c in cols])

    cur.execute("SELECT key, scope, valid_from, value, unit, note, created_by FROM parameter ORDER BY key, scope, valid_from")
    sheet("Parameters", cur.fetchall())
    cur.execute("""SELECT m.meter_point, mr.meter_id, m.level, m.rack_id, date_trunc('hour', mr.ts_start) AS hour,
                          sum(mr.energy_kwh) AS energy_kwh, max(mr.power_w_max) AS power_w_max,
                          count(*) FILTER (WHERE mr.quality <> 'measured') AS flagged_intervals
                   FROM meter_reading mr JOIN meter m USING (meter_id)
                   WHERE mr.ts_start >= %s AND mr.ts_start < %s GROUP BY 1, 2, 3, 4, 5 ORDER BY 5, 2""", (start, end))
    sheet("Meter_Hourly", cur.fetchall())
    cur.execute("SELECT * FROM deployment_energy WHERE ts_start >= %s AND ts_start < %s ORDER BY ts_start, deployment_id",
                (start, end))
    sheet("Allocation", cur.fetchall())
    cur.execute("""SELECT date_trunc('hour', ts_start) AS hour, tenant_id, app_id, api_key_id, deployment_id, route_tier,
                          sum(input_tokens) input_tokens, sum(cache_write_tokens) cache_write_tokens,
                          sum(cache_read_tokens) cache_read_tokens, sum(output_tokens) output_tokens,
                          sum(reasoning_tokens) reasoning_tokens, sum(requests) requests, sum(failed_requests) failed_requests,
                          sum(eot) eot, sum(useful_eot) useful_eot
                   FROM v_billable_usage_eot WHERE ts_start >= %s AND ts_start < %s GROUP BY 1,2,3,4,5,6 ORDER BY 1""", (start, end))
    sheet("Token_Usage", cur.fetchall())
    c = costing.compute(cur, start, end)
    stack = []
    for r in c["racks"]:
        for k, v in r["items"].items():
            stack.append({"rack_id": r["rack_id"], "item": k, "amount": v, "share": v / r["total"] if r["total"] else None})
    sheet("Cost_Stack", stack, ["rack_id", "item", "amount", "share"])
    sheet("Cost_per_Deployment", c["deployments"])
    sheet("Cost_per_Tool", c["tools"])
    sheet("Price_List", c["price_list"])
    cur.execute("""SELECT i.invoice_id, i.tenant_id, i.period_start, i.period_end, i.status, i.total, l.line_no, l.line_type,
                          l.description, l.quantity, l.unit_price_per_million, l.amount, l.info_kwh, l.info_co2_kg
                   FROM invoice i JOIN invoice_line l USING (invoice_id)
                   WHERE i.period_start < %s AND i.period_end > %s ORDER BY 1, 7""", (end.date(), start.date()))
    sheet("Invoices", cur.fetchall())
    info = wb.create_sheet("README", 0)
    info.append(["Cost per Token Meter, flat export"])
    info.append(["Period (UTC)", start.isoformat(), end.isoformat()])
    info.append(["Values only. The workbook layout export (one rack, one day) keeps the formulas."])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(v):
    if isinstance(v, dt.datetime):
        return v.astimezone(dt.timezone.utc).replace(tzinfo=None)
    if isinstance(v, (dict, list)):
        return json.dumps(v, default=str)
    if v is not None and not isinstance(v, (int, float, str, dt.date, bool)):
        try:
            return float(v)
        except (TypeError, ValueError):
            return str(v)
    return v
