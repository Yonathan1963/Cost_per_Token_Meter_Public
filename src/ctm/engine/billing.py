"""Rating and invoicing (sheet "Invoice" of the workbook, plus the three-part tariff).

token tariff:      usage lines per deployment and token class, priced by the rate card
three_part tariff: capacity fee (reserved GPUs) + usage + energy adjustment
                   (attributed kWh x (actual delivered price - base price))
Every line can be traced back to usage rows and allocated energy hours (/trace).
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

import psycopg

from . import allocation, locks
from .costing import delivered_price
from .parameters import Resolver
from .usage_basis import require_clear

CLASS_COLUMNS = {"output": "output_tokens", "reasoning": "reasoning_tokens", "input": "input_tokens",
                 "cache_write": "cache_write_tokens", "cache_read": "cache_read_tokens"}
CLASS_LABEL = {"output": "Output tokens", "reasoning": "Reasoning tokens", "input": "Input tokens, not cached",
               "cache_write": "Input tokens, cache write", "cache_read": "Input tokens, cache read"}


class BillingError(Exception):
    pass


def _contract(cur, tenant_id: str, at: dt.date) -> dict:
    cur.execute("""SELECT * FROM tenant_contract WHERE tenant_id = %s AND valid_from <= %s
                   ORDER BY valid_from DESC LIMIT 1""", (tenant_id, at))
    return cur.fetchone() or {"tariff": "token", "reserved_gpus": 0, "capacity_fee_per_gpu_month": 0,
                              "base_energy_price_per_kwh": None, "rate_card_id": "standard"}


def _lines(cur, tenant_id: str, period_start: dt.date, period_end: dt.date) -> dict:
    """Rate the billing basis of the period. The basis must be current and free of holds."""
    contract = _contract(cur, tenant_id, period_start)
    t0 = dt.datetime.combine(period_start, dt.time(), dt.timezone.utc)
    t1 = dt.datetime.combine(period_end, dt.time(), dt.timezone.utc)

    cur.execute("""SELECT deployment_id, app_id,
                          sum(input_tokens) AS input, sum(cache_write_tokens) AS cache_write,
                          sum(cache_read_tokens) AS cache_read, sum(output_tokens) AS output,
                          sum(reasoning_tokens) AS reasoning, sum(failed_requests) AS failed
                   FROM billable_usage_interval WHERE tenant_id = %s AND ts_start >= %s AND ts_start < %s
                   GROUP BY 1, 2 ORDER BY 1, 2""", (tenant_id, t0, t1))
    usage = cur.fetchall()

    cur.execute("""SELECT deployment_id, date_trunc('hour', ts_start) AS h, sum(facility_kwh) AS kwh, sum(useful_eot) AS eot
                   FROM v_billable_usage_energy WHERE tenant_id = %s AND ts_start >= %s AND ts_start < %s GROUP BY 1, 2""",
                (tenant_id, t0, t1))
    energy_rows = cur.fetchall()
    kwh_dep: dict[str, float] = defaultdict(float)
    for r in energy_rows:
        kwh_dep[r["deployment_id"]] += float(r["kwh"] or 0)

    cur.execute("""SELECT DISTINCT ON (deployment_id, token_class) deployment_id, token_class, price_per_million
                   FROM rate_card WHERE rate_card_id = %s AND valid_from <= %s
                   ORDER BY deployment_id, token_class, valid_from DESC""", (contract["rate_card_id"], period_start))
    prices = {(r["deployment_id"], r["token_class"]): float(r["price_per_million"]) for r in cur.fetchall()}

    res = Resolver.load(cur)
    co2 = res.get("emission.kg_co2_per_kwh", t0)

    lines = []
    # usage lines, aggregated per deployment and token class (apps listed in the description)
    per_dep_class: dict[tuple, int] = defaultdict(int)
    apps_per_dep: dict[str, set] = defaultdict(set)
    for u in usage:
        apps_per_dep[u["deployment_id"]].add(u["app_id"])
        for c in CLASS_COLUMNS:
            per_dep_class[(u["deployment_id"], c)] += int(u[c] or 0)
    eot_share: dict[str, dict[str, float]] = defaultdict(dict)
    cur.execute("""SELECT DISTINCT ON (deployment_id) deployment_id, w_output, w_reasoning, w_input, w_cache_write, w_cache_read
                   FROM token_weight WHERE valid_from <= %s ORDER BY deployment_id, valid_from DESC""", (t1,))
    weights = {r["deployment_id"]: r for r in cur.fetchall()}
    for dep in apps_per_dep:
        w = weights.get(dep)
        weighted = {c: per_dep_class[(dep, c)] * (float(w[f"w_{c}"]) if w else res.get(f"weight.{c}", t0)) for c in CLASS_COLUMNS}
        tot = sum(weighted.values()) or 1
        eot_share[dep] = {c: v / tot for c, v in weighted.items()}

    for (dep, c), qty in sorted(per_dep_class.items()):
        if qty == 0:
            continue
        if (dep, c) not in prices:
            raise BillingError(f"no price in rate card '{contract['rate_card_id']}' for {dep}/{c} valid on {period_start}; "
                               "publish a rate card first (Costs page)")
        price = prices[(dep, c)]
        info_kwh = kwh_dep.get(dep, 0) * eot_share[dep].get(c, 0)
        lines.append({"line_type": "usage", "deployment_id": dep, "app_id": None, "token_class": c, "quantity": qty,
                      "unit_price_per_million": price, "amount": round(qty / 1e6 * price, 2),
                      "info_kwh": round(info_kwh, 4), "info_co2_kg": round(info_kwh * co2, 4),
                      "description": f"{CLASS_LABEL[c]}, {dep} ({', '.join(sorted(apps_per_dep[dep]))})"})

    if contract["tariff"] == "three_part":
        months = (t1 - t0).total_seconds() / 3600 / (res.get("billing.days_per_month", t0) * 24 or 720)
        cap = float(contract["reserved_gpus"]) * float(contract["capacity_fee_per_gpu_month"]) * months
        lines.insert(0, {"line_type": "capacity", "deployment_id": None, "app_id": None, "token_class": None,
                         "quantity": None, "unit_price_per_million": None, "amount": round(cap, 2),
                         "info_kwh": None, "info_co2_kg": None,
                         "description": f"Capacity fee: {contract['reserved_gpus']} reserved GPUs x "
                                        f"{contract['capacity_fee_per_gpu_month']}/GPU-month x {months:.3f} months"})
        base = contract["base_energy_price_per_kwh"]
        if base is not None:
            cur.execute("SELECT site_id, ts_start, energy_per_kwh + grid_per_kwh + tax_per_kwh AS p FROM power_price "
                        "WHERE ts_start >= %s AND ts_start < %s", (t0, t1))
            pp = {(r["site_id"], r["ts_start"]): float(r["p"]) for r in cur.fetchall()}
            cur.execute("SELECT d.deployment_id, min(r.site_id) AS site_id FROM deployment_energy d JOIN rack r USING (rack_id) "
                        "WHERE d.ts_start >= %s AND d.ts_start < %s GROUP BY 1", (t0, t1))
            site_of = {r["deployment_id"]: r["site_id"] for r in cur.fetchall()}
            kwh = cost = 0.0
            for r in energy_rows:
                k = float(r["kwh"] or 0)
                kwh += k
                cost += k * delivered_price(res, pp, site_of.get(r["deployment_id"], ""), r["h"])
            adj = cost - kwh * float(base)
            lines.append({"line_type": "energy_adjustment", "deployment_id": None, "app_id": None, "token_class": None,
                          "quantity": None, "unit_price_per_million": None, "amount": round(adj, 2),
                          "info_kwh": round(kwh, 4), "info_co2_kg": round(kwh * co2, 4),
                          "description": f"Energy adjustment: {kwh:.1f} kWh x (actual {cost / kwh if kwh else 0:.4f}"
                                         f" - base {float(base):.4f}) per kWh"})

    total = round(sum(line["amount"] for line in lines), 2)
    return {"lines": lines, "total": total, "tariff": contract["tariff"],
            "failed": int(sum(int(u["failed"] or 0) for u in usage))}


def _settle(cur, tenant_id: str, period_start: dt.date, period_end: dt.date) -> None:
    """Every unit of work counts once (F-01): refresh the basis and stop on anything undecided.

    The energy is shared again too, because meter readings can arrive or be corrected late (F-04). Hours before the
    first reading keep their stored shares: the retention job may have removed their raw readings.
    """
    t0 = dt.datetime.combine(period_start, dt.time(), dt.timezone.utc)
    t1 = dt.datetime.combine(period_end, dt.time(), dt.timezone.utc)
    cur.execute("SELECT date_trunc('hour', min(ts_start)) AS h FROM meter_reading WHERE ts_start >= %s AND ts_start < %s", (t0, t1))
    metered = cur.fetchone()["h"] or t1
    if metered > t0:
        allocation.ensure_current(cur, t0, metered, actor="billing")
    if metered < t1:
        allocation.allocate(cur, metered, t1, actor="billing")
    require_clear(cur, t0, t1, tenant_id=tenant_id)


def correct(cur, invoice_id: str) -> dict:
    """Create (or recreate) the draft that corrects a final invoice: credit its lines and charge the period again."""
    cur.execute("SELECT * FROM invoice WHERE invoice_id = %s", (invoice_id,))
    old = cur.fetchone()
    if not old:
        raise BillingError("invoice not found")
    if old["status"] != "final":
        raise BillingError(f"invoice {invoice_id} is not final; create the draft again instead")
    cur.execute("SELECT invoice_id FROM invoice WHERE corrects = %s AND status = 'final'", (invoice_id,))
    newer = cur.fetchone()
    if newer:
        raise BillingError(f"invoice {invoice_id} already has the correction {newer['invoice_id']}; correct that one")
    return generate(cur, old["tenant_id"], old["period_start"], old["period_end"], corrects=old)


def _credits(cur, old: dict) -> list[dict]:
    """The charges of the old invoice with the opposite sign. Its own credits belong to the invoice before it."""
    cur.execute("SELECT * FROM invoice_line WHERE invoice_id = %s AND line_type <> 'credit' ORDER BY line_no", (old["invoice_id"],))
    return [{**x, "line_type": "credit", "description": f"Credit for {old['invoice_id']}: {x['description'] or x['line_type']}",
             **{k: None if x[k] is None else -x[k] for k in ("quantity", "amount", "info_kwh", "info_co2_kg")}} for x in cur.fetchall()]


def generate(cur, tenant_id: str, period_start: dt.date, period_end: dt.date, *, corrects: dict | None = None) -> dict:
    """Create (or recreate) the draft invoice of a tenant for [period_start, period_end)."""
    if period_end <= period_start:
        raise BillingError("period_end must be after period_start")
    cur.execute("SELECT * FROM tenant WHERE tenant_id = %s", (tenant_id,))
    tenant = cur.fetchone()
    if not tenant:
        raise BillingError(f"unknown tenant {tenant_id}")
    if corrects is None:
        cur.execute("""SELECT invoice_id, period_start, period_end FROM invoice WHERE tenant_id = %s AND status = 'final'
                       AND period_start < %s AND period_end > %s ORDER BY corrects IS NOT NULL, invoice_id LIMIT 1""",
                    (tenant_id, period_end, period_start))
        other = cur.fetchone()
        if other:
            raise BillingError(f"invoice {other['invoice_id']} for {other['period_start']} to {other['period_end']} is already final; "
                               "periods must not overlap, create a correction of that invoice instead")
    elif (tenant.get("currency") or "USD") != corrects["currency"]:
        raise BillingError(f"invoice {corrects['invoice_id']} is in {corrects['currency']}, but the tenant now uses {tenant['currency']}")
    _settle(cur, tenant_id, period_start, period_end)

    # remove an earlier draft of the same kind (a final invoice is protected by a trigger)
    reference = corrects["invoice_id"] if corrects else None
    draft = """status = 'draft' AND tenant_id = %s AND period_start = %s AND period_end = %s AND corrects IS NOT DISTINCT FROM %s"""
    old_draft = (tenant_id, period_start, period_end, reference)
    cur.execute(f"DELETE FROM invoice_line WHERE invoice_id IN (SELECT invoice_id FROM invoice WHERE {draft})", old_draft)
    cur.execute(f"DELETE FROM invoice WHERE {draft}", old_draft)

    invoice_id = f"INV-{tenant_id}-{period_start:%Y%m%d}-{period_end:%Y%m%d}".replace(" ", "_")
    if corrects:                                                  # INV-...-C1 corrects INV-..., INV-...-C2 corrects INV-...-C1
        base, _, n = reference.rpartition("-C")
        invoice_id = f"{base}-C{int(n) + 1}" if corrects["corrects"] and n.isdigit() else f"{reference}-C1"
    # Taken before the inputs are read: if one changes in between, the fingerprint is the older one and the
    # draft cannot become final. Stored after the lines, because a change of lines removes it.
    cur.execute("SELECT ctm_invoice_basis(%s, %s, %s) AS digest", (tenant_id, period_start, period_end))
    digest = cur.fetchone()["digest"]
    rated = _lines(cur, tenant_id, period_start, period_end)
    lines, total = rated["lines"], rated["total"]
    if corrects:
        lines = _credits(cur, corrects) + lines
        total = round(sum(float(line["amount"]) for line in lines), 2)
    cur.execute("""INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, currency, total, corrects)
                   VALUES (%s,%s,%s,%s,'draft',%s,%s,%s)""",
                (invoice_id, tenant_id, period_start, period_end, tenant.get("currency") or "USD", total, reference))
    for i, line in enumerate(lines, start=1):
        cur.execute("""INSERT INTO invoice_line (invoice_id, line_no, deployment_id, app_id, token_class, quantity,
                                                 unit_price_per_million, amount, info_kwh, info_co2_kg, line_type, description)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (invoice_id, i, line["deployment_id"], line["app_id"], line["token_class"], line["quantity"],
                     line["unit_price_per_million"], line["amount"], line["info_kwh"], line["info_co2_kg"],
                     line["line_type"], line["description"]))
    cur.execute("UPDATE invoice SET basis_digest = %s WHERE invoice_id = %s", (digest, invoice_id))
    return {"invoice_id": invoice_id, "tenant_id": tenant_id, "corrects": reference, "tariff": rated["tariff"], "total": total,
            "lines": lines, "failed_requests_not_billed_as_useful": rated["failed"]}


def finalize(cur, invoice_id: str) -> None:
    """Close a draft. The database refuses if usage, prices, energy or the contract changed since (migration 0008)."""
    locks.basis(cur)                                              # a second request sees the result of the first one
    cur.execute("SELECT * FROM invoice WHERE invoice_id = %s", (invoice_id,))
    inv = cur.fetchone()
    if not inv:
        raise BillingError("invoice not found")
    if inv["status"] != "draft":
        raise BillingError(f"invoice {invoice_id} is already final")
    _settle(cur, inv["tenant_id"], inv["period_start"], inv["period_end"])
    try:
        cur.execute("UPDATE invoice SET status = 'final', finalized_at = now() WHERE invoice_id = %s AND status = 'draft'",
                    (invoice_id,))
    except psycopg.Error as e:
        if e.sqlstate == "CTM01":
            raise BillingError("usage arrived while the invoice was being closed; try again") from e
        if e.sqlstate in ("CTM02", "CTM03", "CTM04"):             # inconsistent, outdated, or a second charge
            raise BillingError(e.diag.message_primary) from e
        raise
    if cur.rowcount != 1:
        raise BillingError("invoice not found or not a draft")


def trace(cur, invoice_id: str, *, live: bool = False) -> dict:
    """Lead an invoice back to usage rows and allocated energy hours (FR-09).

    A final invoice is traced with the evidence that was frozen with it (F-06). live=True shows the current data
    instead. evidence.state says what the rows are: frozen, live, unavailable (final before migration 0011) or damaged.
    """
    cur.execute("SELECT * FROM invoice WHERE invoice_id = %s", (invoice_id,))
    inv = cur.fetchone()
    if not inv:
        raise BillingError("invoice not found")
    if inv["status"] == "final" and not live:
        return {"invoice": inv, **_frozen(cur, invoice_id)}
    t0 = dt.datetime.combine(inv["period_start"], dt.time(), dt.timezone.utc)
    t1 = dt.datetime.combine(inv["period_end"], dt.time(), dt.timezone.utc)
    cur.execute("""SELECT usage_id, ts_start, ts_end, app_id, api_key_id, deployment_id, input_tokens, cache_write_tokens,
                          cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests, source, basis, policy_id
                   FROM billable_usage_interval WHERE tenant_id = %s AND ts_start >= %s AND ts_start < %s
                   ORDER BY ts_start LIMIT 5000""", (inv["tenant_id"], t0, t1))
    usage = cur.fetchall()
    cur.execute("""SELECT de.* FROM deployment_energy de
                   WHERE de.ts_start >= %s AND de.ts_start < %s
                     AND de.deployment_id IN (SELECT DISTINCT deployment_id FROM billable_usage_interval
                                              WHERE tenant_id = %s AND ts_start >= %s AND ts_start < %s)
                   ORDER BY ts_start, deployment_id""", (t0, t1, inv["tenant_id"], t0, t1))
    energy = cur.fetchall()
    # the meter readings behind those hours, with their quality flags
    racks = sorted({e["rack_id"] for e in energy})
    cur.execute("""SELECT m.meter_id, m.meter_point, m.level, mr.quality, count(*) AS intervals,
                          round(sum(mr.energy_kwh), 6) AS energy_kwh
                   FROM meter_reading mr
                   JOIN meter m USING (meter_id)
                   LEFT JOIN node n ON n.node_id = m.node_id
                   LEFT JOIN gpu g ON g.gpu_uuid = m.gpu_uuid
                   LEFT JOIN node gn ON gn.node_id = g.node_id
                   WHERE mr.ts_start >= %s AND mr.ts_start < %s
                     AND COALESCE(m.rack_id, n.rack_id, gn.rack_id) = ANY(%s)
                   GROUP BY 1, 2, 3, 4 ORDER BY 2, 1, 4""", (t0, t1, racks))
    return {"invoice": inv, "usage_rows": usage, "energy_hours": energy, "meter_readings": cur.fetchall(), "evidence": {"state": "live"}}


def _frozen(cur, invoice_id: str) -> dict:
    cur.execute("""SELECT ctm_invoice_evidence_problem(i.invoice_id) AS problem, e.content -> 'inputs' AS inputs, e.digest, e.created_at
                   FROM invoice i LEFT JOIN invoice_evidence e USING (invoice_id) WHERE invoice_id = %s""", (invoice_id,))
    e = cur.fetchone()
    if e["problem"]:                                              # show nothing rather than something that may be wrong
        state = {"state": "damaged", "reason": e["problem"]} if e["problem"] != "missing" else {
            "state": "unavailable", "reason": "this invoice became final before evidence was stored"}
        return {"usage_rows": [], "energy_hours": [], "meter_readings": [], "evidence": state}
    inputs = e["inputs"]
    return {"usage_rows": inputs.pop("usage", []), "energy_hours": inputs.pop("energy", []), "meter_readings": inputs.pop("reading", []),
            "inputs": inputs, "evidence": {"state": "frozen", "digest": e["digest"], "created_at": e["created_at"]}}


def check_evidence(cur) -> dict:
    """Check the evidence of all final invoices."""
    cur.execute("""SELECT i.invoice_id, ctm_invoice_evidence_problem(i.invoice_id) AS problem FROM invoice i
                   WHERE i.status = 'final' ORDER BY 1""")
    rows = cur.fetchall()
    damaged = {r["invoice_id"]: r["problem"] for r in rows if r["problem"] not in (None, "missing")}
    missing = [r["invoice_id"] for r in rows if r["problem"] == "missing"]
    return {"final": len(rows), "frozen": len(rows) - len(damaged) - len(missing), "unavailable": missing, "damaged": damaged}
