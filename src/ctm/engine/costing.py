"""Full cost stack, cost per useful EOT and the price list.

Mirrors the sheets "Cost_Stack" and "Cost_per_Token" of the companion workbook:

* Fixed monthly costs per rack (depreciation, facility capacity, software, staff,
  security, WAN) come from cost_pool, or are derived from parameters, and are
  prorated to the period: hours / (days_per_month x 24).
* Electricity = facility kWh x delivered price (power_price, else parameters).
* Demand charge = peak rack kW x PUE x $/kW-month, prorated.
* Fixed cost is shared between deployments by reserved GPU-hours, then by useful
  EOT within a deployment. Energy (incl. demand share) follows the measurement.
* Price per token class = full cost per useful EOT x weight x (1 + margin).
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
from collections import defaultdict

from . import locks
from .parameters import Resolver
from .usage_basis import UnresolvedUsage, allocation_is_stale, require_clear

TOKEN_CLASSES = ["output", "reasoning", "input", "cache_write", "cache_read"]
FIXED_ITEMS = ["depreciation", "facility", "software", "staff", "security", "wan"]


def _month_starts(start: dt.datetime, end: dt.datetime):
    m = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while m < end:
        nxt = (m.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield m, nxt
        m = nxt


def _fixed_monthly_from_params(res: Resolver, at: dt.datetime, rack: dict) -> dict[str, float]:
    r, s = rack["rack_id"], rack["site_id"]
    g = lambda k: res.get(k, at, rack=r, site=s)  # noqa: E731
    contracted = float(rack["contracted_kw"]) if rack.get("contracted_kw") is not None else g("rack.contracted_kw")
    return {
        "depreciation": (g("rack.gpu_servers") * g("rack.price_per_server") + g("rack.network_share")
                         + g("rack.storage_share")) / g("rack.depreciation_months"),
        "facility": g("facility.capacity_per_kw_month") * contracted,
        "software": g("cost.software_month"),
        "staff": g("cost.staff_month"),
        "security": g("cost.security_month"),
        "wan": g("cost.wan_month"),
    }


def delivered_price(res: Resolver, prices: dict, site: str, h: dt.datetime, rack: str | None = None) -> float:
    p = prices.get((site, h))
    if p is not None:
        return p
    return (res.get("price.energy_per_kwh", h, rack=rack, site=site) + res.get("price.grid_per_kwh", h, rack=rack, site=site)
            + res.get("price.tax_per_kwh", h, rack=rack, site=site))


def compute(cur, start: dt.datetime, end: dt.datetime) -> dict:
    """Cost stack per rack, cost per deployment and per tool, price list. Period [start, end)."""
    res = Resolver.load(cur)
    period_h = (end - start).total_seconds() / 3600
    cur.execute("SELECT rack_id, site_id, contracted_kw FROM rack ORDER BY rack_id")
    racks = {r["rack_id"]: r for r in cur.fetchall()}

    cur.execute("""SELECT site_id, ts_start, energy_per_kwh + grid_per_kwh + tax_per_kwh AS p
                   FROM power_price WHERE ts_start >= %s AND ts_start < %s""", (start, end))
    prices = {(r["site_id"], r["ts_start"]): float(r["p"]) for r in cur.fetchall()}

    cur.execute("""SELECT de.*, r.site_id FROM deployment_energy de JOIN rack r USING (rack_id)
                   WHERE de.ts_start >= %s AND de.ts_start < %s""", (start, end))
    energy_rows = cur.fetchall()

    cur.execute("""SELECT site_id, avg(pue) AS pue FROM pue_reading WHERE ts_start >= %s AND ts_start < %s
                   GROUP BY 1""", (start, end))
    pue_measured = {r["site_id"]: float(r["pue"]) for r in cur.fetchall()}

    # peak rack kW: max over intervals of the sum of the rack feeds (power_w_max), else hourly average
    cur.execute("""
        WITH s AS (SELECT m.rack_id, mr.ts_start, sum(mr.power_w_max) AS w, sum(mr.energy_kwh) AS kwh,
                          extract(epoch FROM max(mr.ts_end) - min(mr.ts_start)) / 3600 AS hrs
                   FROM meter_reading mr JOIN meter m USING (meter_id)
                   WHERE m.level = 'rack' AND m.quantity = 'electric' AND mr.ts_start >= %s AND mr.ts_start < %s
                   GROUP BY 1, 2)
        SELECT rack_id, max(w) / 1000 AS peak_kw, max(kwh / NULLIF(hrs, 0)) AS peak_avg_kw FROM s GROUP BY 1""",
                (start, end))
    peaks = {r["rack_id"]: float(r["peak_kw"] if r["peak_kw"] is not None else (r["peak_avg_kw"] or 0))
             for r in cur.fetchall()}

    # reserved GPU-hours per rack and deployment in the period
    cur.execute("""
        SELECT n.rack_id, ga.deployment_id,
               sum(extract(epoch FROM least(coalesce(ga.ts_end, %(end)s), %(end)s) - greatest(ga.ts_start, %(start)s))) / 3600
                   AS gpu_hours
        FROM gpu_assignment ga JOIN gpu g USING (gpu_uuid) JOIN node n ON n.node_id = g.node_id
        WHERE ga.ts_start < %(end)s AND (ga.ts_end IS NULL OR ga.ts_end > %(start)s)
        GROUP BY 1, 2""", {"start": start, "end": end})
    gpu_hours: dict[str, dict[str, float]] = defaultdict(dict)
    for r in cur.fetchall():
        gpu_hours[r["rack_id"]][r["deployment_id"]] = float(r["gpu_hours"])

    cur.execute("SELECT month, rack_id, item, amount FROM cost_pool WHERE month >= %s AND month < %s",
                (start.date().replace(day=1), end.date()))
    pools: dict[tuple, dict[str, float]] = defaultdict(dict)
    for r in cur.fetchall():
        pools[(r["month"], r["rack_id"])][r["item"]] = float(r["amount"])

    # ---------- per rack ----------
    rack_out = {}
    dep_acc: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    by_rack_dep: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for e in energy_rows:
        p = delivered_price(res, prices, e["site_id"], e["ts_start"], e["rack_id"])
        d = by_rack_dep[e["rack_id"]][e["deployment_id"]]
        d["facility_kwh"] += float(e["facility_kwh"] or 0)
        d["it_kwh"] += float(e["it_kwh"] or 0)
        d["useful_eot"] += float(e["useful_eot"] or 0)
        d["electricity"] += float(e["facility_kwh"] or 0) * p

    for rack_id, deps in by_rack_dep.items():
        rack = racks[rack_id]
        items = defaultdict(float)
        for m0, m1 in _month_starts(start, end):
            ov = (min(end, m1) - max(start, m0)).total_seconds() / 3600
            dpm = res.get("billing.days_per_month", m0, rack=rack_id, site=rack["site_id"])
            month_h = dpm * 24 if dpm > 0 else calendar.monthrange(m0.year, m0.month)[1] * 24
            monthly = pools.get((m0.date(), rack_id)) or _fixed_monthly_from_params(res, m0, rack)
            for k, v in monthly.items():
                items[k] += v * ov / month_h
            # demand charge, prorated the same way
            pue = pue_measured.get(rack["site_id"]) or res.get("facility.pue", m0, rack=rack_id, site=rack["site_id"])
            items["demand"] += peaks.get(rack_id, 0) * pue * res.get(
                "price.demand_per_kw_month", m0, rack=rack_id, site=rack["site_id"]) * ov / month_h
        items["electricity"] = sum(d["electricity"] for d in deps.values())
        total = sum(items.values())
        fac_kwh = sum(d["facility_kwh"] for d in deps.values())
        it_kwh = sum(d["it_kwh"] for d in deps.values())
        useful = sum(d["useful_eot"] for d in deps.values())
        fixed_pool = total - items["electricity"] - items["demand"]
        gh = gpu_hours.get(rack_id, {})
        gh_total = sum(gh.values())
        for dep_id, d in deps.items():
            share_gpu = gh.get(dep_id, 0) / gh_total if gh_total > 0 else (d["it_kwh"] / it_kwh if it_kwh else 0)
            energy_cost = d["electricity"] + (items["demand"] * d["facility_kwh"] / fac_kwh if fac_kwh else 0)
            fixed = fixed_pool * share_gpu
            acc = dep_acc[dep_id]
            acc["gpus_reserved"] += gh.get(dep_id, 0) / period_h if period_h else 0
            acc["useful_eot"] += d["useful_eot"]
            acc["facility_kwh"] += d["facility_kwh"]
            acc["energy_cost"] += energy_cost
            acc["fixed_cost"] += fixed
        contracted = float(rack["contracted_kw"]) if rack["contracted_kw"] is not None else res.get(
            "rack.contracted_kw", start, rack=rack_id, site=rack["site_id"])
        avg_kw = it_kwh / period_h if period_h else 0
        rack_out[rack_id] = {
            "rack_id": rack_id, "items": dict(items), "total": total,
            "energy_share": (items["electricity"] + items["demand"]) / total if total else 0,
            "facility_kwh": fac_kwh, "it_kwh": it_kwh, "useful_eot": useful,
            "full_cost_per_m_eot": total / useful * 1e6 if useful else None,
            "energy_cost_per_m_eot": (items["electricity"] + items["demand"]) / useful * 1e6 if useful else None,
            "avg_it_kw": avg_kw, "utilization": avg_kw / contracted if contracted else None,
            "peak_kw": peaks.get(rack_id, 0),
        }

    # ---------- per deployment ----------
    cur.execute("SELECT deployment_id, model_name, tier, kind FROM deployment")
    dep_meta = {r["deployment_id"]: r for r in cur.fetchall()}
    deployments = {}
    for dep_id, a in dep_acc.items():
        full = a["energy_cost"] + a["fixed_cost"]
        deployments[dep_id] = {
            "deployment_id": dep_id, "model_name": dep_meta.get(dep_id, {}).get("model_name"),
            "tier": dep_meta.get(dep_id, {}).get("tier"),
            "gpus_reserved": a["gpus_reserved"], "useful_eot": a["useful_eot"], "facility_kwh": a["facility_kwh"],
            "energy_cost": a["energy_cost"], "fixed_cost": a["fixed_cost"], "full_cost": full,
            "full_cost_per_m_eot": full / a["useful_eot"] * 1e6 if a["useful_eot"] else None,
            "joule_per_useful_eot": a["facility_kwh"] * 3.6e6 / a["useful_eot"] if a["useful_eot"] else None,
        }

    # ---------- per tool (app) ----------
    cur.execute("""SELECT app_id, tenant_id, deployment_id, sum(useful_eot) AS useful_eot, sum(facility_kwh) AS kwh,
                          sum(requests) AS requests, sum(failed_requests) AS failed
                   FROM v_billable_usage_energy WHERE ts_start >= %s AND ts_start < %s GROUP BY 1, 2, 3 ORDER BY 3, 1""",
                (start, end))
    tools = []
    for r in cur.fetchall():
        d = deployments.get(r["deployment_id"])
        u, kwh = float(r["useful_eot"] or 0), float(r["kwh"] or 0)
        if d and d["facility_kwh"] and d["useful_eot"]:
            ecost = d["energy_cost"] * kwh / d["facility_kwh"]
            fcost = d["fixed_cost"] * u / d["useful_eot"]
        else:
            ecost = fcost = 0.0
        tools.append({"app_id": r["app_id"], "tenant_id": r["tenant_id"], "deployment_id": r["deployment_id"],
                      "requests": int(r["requests"] or 0), "failed_requests": int(r["failed"] or 0),
                      "useful_eot": u, "facility_kwh": kwh, "energy_cost": ecost, "fixed_cost": fcost,
                      "full_cost_per_m_eot": (ecost + fcost) / u * 1e6 if u else None,
                      "wh_per_1000_eot": kwh * 1e6 / u if u else None})

    # ---------- price list ----------
    margin = res.get("billing.margin", start)
    cur.execute("""SELECT DISTINCT ON (deployment_id) deployment_id, w_output, w_reasoning, w_input, w_cache_write, w_cache_read
                   FROM token_weight WHERE valid_from <= %s ORDER BY deployment_id, valid_from DESC""", (end,))
    weights = {r["deployment_id"]: r for r in cur.fetchall()}
    price_list = []
    for dep_id, d in deployments.items():
        if not d["full_cost_per_m_eot"]:
            continue
        w = weights.get(dep_id)
        for c in TOKEN_CLASSES:
            wc = float(w[f"w_{c}"]) if w else res.get(f"weight.{c}", start)
            cost = d["full_cost_per_m_eot"] * wc
            price_list.append({"deployment_id": dep_id, "token_class": c, "weight": wc,
                               "cost_per_million": cost, "price_per_million": cost * (1 + margin)})

    tot = sum(r["total"] for r in rack_out.values())
    tot_eot = sum(r["useful_eot"] for r in rack_out.values())
    return {"start": start.isoformat(), "end": end.isoformat(), "hours": period_h, "margin": margin,
            "racks": list(rack_out.values()), "deployments": list(deployments.values()), "tools": tools,
            "price_list": price_list,
            "summary": {"total_cost": tot, "useful_eot": tot_eot,
                        "full_cost_per_m_eot": tot / tot_eot * 1e6 if tot_eot else None,
                        "facility_kwh": sum(r["facility_kwh"] for r in rack_out.values()),
                        "energy_share": (sum(r["items"].get("electricity", 0) + r["items"].get("demand", 0)
                                             for r in rack_out.values()) / tot) if tot else None}}


def _price(p: dict) -> tuple:
    return p["deployment_id"], p["token_class"], round(p["price_per_million"], 6)


def publish_rate_card(cur, result: dict, rate_card_id: str, valid_from: dt.date) -> int:
    """Store the prices of compute(). Refused if usage is held, or if the result is not the current one."""
    start, end = dt.datetime.fromisoformat(result["start"]), dt.datetime.fromisoformat(result["end"])
    locks.basis(cur)
    require_clear(cur, start, end,
                  deployments=sorted({d["deployment_id"] for d in result["deployments"]}))
    now = compute(cur, start, end)["price_list"]
    if allocation_is_stale(cur, start, end) or [_price(p) for p in now] != [_price(p) for p in result["price_list"]]:
        raise UnresolvedUsage("usage, energy or cost changed since these prices were computed; compute them again", start, end)
    rows = [(rate_card_id, p["deployment_id"], p["token_class"], round(p["price_per_million"], 6), valid_from)
            for p in result["price_list"]]
    cur.executemany("""INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                       VALUES (%s,%s,%s,%s,%s)
                       ON CONFLICT (rate_card_id, deployment_id, token_class, valid_from)
                       DO UPDATE SET price_per_million = EXCLUDED.price_per_million""", rows)
    cur.execute("""INSERT INTO rate_card_source (rate_card_id, valid_from, period_start, period_end, prices) VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (rate_card_id, valid_from) DO UPDATE SET period_start = EXCLUDED.period_start, prices = EXCLUDED.prices,
                       period_end = EXCLUDED.period_end, published_at = now(), checked_at = NULL""",
                (rate_card_id, valid_from, start, end, json.dumps([_price(p) for p in result["price_list"]])))
    return len(rows)


PRICE_DRIFT = 0.01      # smaller changes are normal, for example the last minutes of a period that ended just now


def check_rate_cards(cur, now: dt.datetime) -> dict:
    """Warn if a rate card in use, or a future one, would get other prices today. Each is checked once per hour."""
    cur.execute("""SELECT * FROM rate_card_source s
                   WHERE (checked_at IS NULL OR checked_at <= %s) AND EXISTS (
                       SELECT 1 FROM rate_card r WHERE (r.rate_card_id, r.valid_from) = (s.rate_card_id, s.valid_from)
                         AND NOT EXISTS (SELECT 1 FROM rate_card n WHERE (n.rate_card_id, n.deployment_id, n.token_class)
                                             = (r.rate_card_id, r.deployment_id, r.token_class)
                                         AND n.valid_from > r.valid_from AND n.valid_from <= %s))
                   ORDER BY rate_card_id, valid_from""", (now - dt.timedelta(hours=1), now.date()))
    sources, stale = cur.fetchall(), []
    for s in sources:
        today = {(p["deployment_id"], p["token_class"]): p["price_per_million"]
                 for p in compute(cur, s["period_start"], s["period_end"])["price_list"]}
        published = {(d, c): price for d, c, price in s["prices"]}
        drift = {k: abs(today.get(k, 0) - published.get(k, 0)) / (published.get(k) or today.get(k) or 1)
                 for k in sorted(today.keys() | published.keys())}
        worst = max(drift, key=drift.get, default=None)
        if worst and drift[worst] > PRICE_DRIFT:
            stale.append(s["rate_card_id"])
            message = (f"usage, energy or cost changed since rate card '{s['rate_card_id']}' of {s['valid_from']} was published: "
                       f"{'/'.join(worst)} was {published.get(worst, 0):.4f} per million and would be {today.get(worst, 0):.4f} today")
            cur.execute("""INSERT INTO alert (kind, severity, entity, day, message) VALUES ('stale_rate_card', 'warning', %s, %s, %s)
                           ON CONFLICT (kind, entity, day) DO UPDATE SET message = EXCLUDED.message, ts = now(), acknowledged = false
                           WHERE alert.message <> EXCLUDED.message""", (s["rate_card_id"], s["valid_from"], message))
        else:
            cur.execute("""UPDATE alert SET acknowledged = true WHERE kind = 'stale_rate_card' AND entity = %s AND day = %s
                           AND NOT acknowledged""", (s["rate_card_id"], s["valid_from"]))
        cur.execute("UPDATE rate_card_source SET checked_at = %s WHERE (rate_card_id, valid_from) = (%s, %s)",
                    (now, s["rate_card_id"], s["valid_from"]))
    return {"checked": len(sources), "stale": stale}
