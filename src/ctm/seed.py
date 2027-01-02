"""Seed data: catalog defaults, the sample rack of the article, demo principals and backfill."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging

from .engine import locks, usage_sources
from .engine.parameters import CATALOG
from .sim import model

log = logging.getLogger("ctm.seed")
T0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)

# Extensible characterization: definitions shipped by default (add your own in the UI or API)
CHARACTERISTICS = [
    # key, entity, en, de, type, unit, enum, kinds, order, description
    ("params_active_billion", "deployment", "Active parameters", "Aktive Parameter", "number", "billion", None,
     ["llm", "slm", "reasoning_llm", "encoder"], 10, "Active parameters per token (MoE: active, not total)"),
    ("context_window", "deployment", "Context window", "Kontextfenster", "integer", "tokens", None,
     ["llm", "slm", "reasoning_llm"], 20, None),
    ("quantization", "deployment", "Quantization", "Quantisierung", "enum", None,
     ["BF16", "FP8", "FP4", "INT8", "INT4"], ["llm", "slm", "reasoning_llm", "encoder"], 30, None),
    ("gpu_type", "deployment", "GPU type", "GPU-Typ", "text", None, None, None, 40, "e.g. H100 SXM, B200, CPU only"),
    ("max_batch", "deployment", "Max batch size", "Max. Batchgröße", "integer", "requests", None,
     ["llm", "slm", "reasoning_llm"], 50, None),
    ("quality_score", "deployment", "Quality score (own eval)", "Qualitätswert (eigene Evaluierung)", "number", "0..1",
     None, None, 60, "Result of your own benchmark for the tasks routed to this deployment"),
    ("p50_latency_ms", "deployment", "Latency p50", "Latenz p50", "integer", "ms", None, None, 70, None),
    ("deterministic", "deployment", "Deterministic", "Deterministisch", "boolean", None, None, None, 80,
     "Same input gives the same output (required for regulated decisions)"),
    ("explainability", "deployment", "Explainability", "Erklärbarkeit", "enum", None,
     ["exact", "approximate", "none"], None, 90, "exact = e.g. rules or TreeSHAP on trees"),
    ("n_trees", "deployment", "Number of trees", "Anzahl Bäume", "integer", None, None, ["gbdt"], 100, None),
    ("tree_depth", "deployment", "Tree depth", "Baumtiefe", "integer", None, None, ["gbdt"], 110, None),
    ("rule_count", "deployment", "Number of rules", "Anzahl Regeln", "integer", None, None, ["rules"], 120, None),
    ("cache_hit_rate", "deployment", "Cache hit rate", "Cache-Trefferquote", "number", "0..1", None, ["cache"], 130, None),
    ("data_source", "deployment", "System of record", "Führendes System", "text", None, None, ["sql", "search", "rules"],
     140, "Which system answers (ERP, CRM, search index)"),
    ("energy_per_call_j", "deployment", "Energy per call (if not metered)", "Energie pro Aufruf (falls nicht gemessen)",
     "number", "J", None, ["rules", "cache", "sql", "search", "calculator", "gbdt"], 150,
     "Documented estimate for paths that run on shared CPUs"),
    ("task_type", "app", "Task type", "Aufgabentyp", "enum", None,
     ["tabular_decision", "classify", "extract", "answer", "generate", "agent"], None, 10, None),
    ("data_classification", "app", "Data classification", "Datenklassifizierung", "enum", None,
     ["public", "internal", "confidential", "restricted"], None, 20, None),
]

KINDS_NOTE = "llm, slm, reasoning_llm, encoder, gbdt, linear, tabpfn, rules, cache, sql, search, calculator, other"

DEMO_PRINCIPALS = [
    ("demo-operator", "Demo operator", "operator", None, "demo-operator-token"),
    ("demo-finance", "Demo finance", "finance", None, "demo-finance-token"),
    ("demo-auditor", "Demo auditor", "auditor", None, "demo-auditor-token"),
    ("demo-engineering", "Engineering (tenant admin)", "tenant_admin", "engineering", "demo-engineering-token"),
    ("demo-cs", "Customer Service (viewer)", "tenant_viewer", "customer-service", "demo-cs-token"),
    ("demo-gateway", "AI gateway (ingest)", "ingest", None, "demo-ingest-token"),
]


def sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def seed_catalog(cur) -> None:
    for p in CATALOG:
        cur.execute("""INSERT INTO parameter (key, scope, valid_from, value, unit, note)
                       VALUES (%s,'global',%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (p.key, T0, p.default, p.unit, f"Default (workbook Parameters!{p.cell})" if p.cell else "Default"))
    for c in CHARACTERISTICS:
        cur.execute("""INSERT INTO characteristic_def (key, entity, label_en, label_de, datatype, unit, enum_values,
                                                       applies_to_kinds, sort_order, description)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (key) DO NOTHING""",
                    (c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9]))


def ensure_principal(cur, pid, name, role, tenant, token) -> None:
    cur.execute("""INSERT INTO principal (principal_id, name, role, tenant_id, token_sha256)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT (principal_id) DO NOTHING""", (pid, name, role, tenant, sha(token)))


def bootstrap(cur, token: str | None) -> None:
    if not token:
        return
    cur.execute("SELECT ctm_first_operator(%s) AS created", (sha(token),))
    if cur.fetchone()["created"]:
        log.info("created bootstrap operator")


def seed_demo(cur, *, adapters: str = "sim", sim_host: str = "simulator") -> None:
    """The sample rack of the article with simulated meters. adapters = 'sim' or 'protocols'."""
    locks.basis(cur)                                              # before the first audited write
    cur.execute("SELECT 1 FROM site WHERE site_id = %s", (model.SITE["site_id"],))
    if cur.fetchone():
        return
    s, r = model.SITE, model.RACK
    cur.execute("INSERT INTO site VALUES (%s,%s,%s,%s)", (s["site_id"], s["name"], s["country"], s["grid_zone"]))
    cur.execute("INSERT INTO rack VALUES (%s,%s,%s,%s,%s)",
                (r["rack_id"], r["site_id"], r["room"], r["contracted_kw"], r["cost_center"]))
    for key, d in model.DEPLOYMENTS.items():
        cur.execute("""INSERT INTO deployment (deployment_id, model_name, model_version, params_billion, precision, engine,
                                               parallelism, valid_from, tier, kind, description, attributes)
                       VALUES (%s,%s,'v1',%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (d["deployment_id"], d["model_name"], d["params_billion"], d["precision"], d["engine"],
                     d["parallelism"], T0, d["tier"], d["kind"], f"Deployment {key} of the sample rack",
                     json.dumps({"params_active_billion": d["params_billion"], "quantization": "FP8",
                                 "gpu_type": "H100 SXM", "context_window": 128000,
                                 "deterministic": False, "explainability": "none"})))
        cur.execute("INSERT INTO token_weight (deployment_id, valid_from, method) VALUES (%s,%s,%s)",
                    (d["deployment_id"], T0, "starting values, article Table 1"))
    # catalog entries without GPUs: the other tiers of the router (Table 13)
    extra = [
        ("rules-order-status", "Order status rules + SQL lookup", "T0", "rules", "Rules engine on shared CPUs",
         {"rule_count": 140, "deterministic": True, "explainability": "exact", "data_source": "ERP",
          "energy_per_call_j": 0.05}),
        ("semantic-cache", "Semantic cache", "T0", "cache", "Exact and semantic cache in the gateway",
         {"cache_hit_rate": 0.22, "deterministic": True}),
        ("gbdt-credit", "Gradient-boosted trees, credit decision", "T1", "gbdt", "XGBoost on CPU, TreeSHAP explanations",
         {"n_trees": 500, "tree_depth": 6, "deterministic": True, "explainability": "exact", "quality_score": 0.95,
          "energy_per_call_j": 0.0001}),
        ("llm70b-reasoning", "Large model 70B with reasoning and tools", "T4", "reasoning_llm",
         "Same weights as llm70b-fp8, reasoning budget and tool use enabled",
         {"params_active_billion": 70, "quantization": "FP8", "context_window": 128000, "explainability": "none"}),
    ]
    for dep_id, name, tier, kind, desc, attrs in extra:
        cur.execute("""INSERT INTO deployment (deployment_id, model_name, valid_from, tier, kind, engine, description, attributes)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (dep_id, name, T0, tier, kind, kind, desc, json.dumps(attrs)))
    # nodes, GPUs, assignments
    for i, n in enumerate(model.NODES, start=1):
        dep = model.DEPLOYMENTS[n["deployment"]]["deployment_id"]
        cur.execute("INSERT INTO node VALUES (%s,%s,'HGX H100 8-GPU',8,280000,'2026-01-01',48)", (n["node_id"], r["rack_id"]))
        for sl in range(8):
            u = model.gpu_uuid(i, sl)
            cur.execute("INSERT INTO gpu VALUES (%s,%s,%s,'H100 SXM')", (u, n["node_id"], sl))
            cur.execute("""INSERT INTO gpu_assignment (gpu_uuid, deployment_id, pod, namespace, ts_start)
                           VALUES (%s,%s,%s,'inference',%s)""", (u, dep, f"{dep}-{(i - 1) if i <= 3 else sl}", T0))
    # tenants, apps, keys, contracts
    for name, tid in model.TENANTS.items():
        mode = {"engineering": "chargeback", "customer-service": "showback", "finance": "chargeback"}[tid]
        cur.execute("INSERT INTO tenant (tenant_id, name, cost_center, billing_mode) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (tenant_id) DO UPDATE SET cost_center = EXCLUDED.cost_center, billing_mode = EXCLUDED.billing_mode",
                    (tid, name, f"CC-{tid[:3].upper()}", mode))
    for row in model.SAMPLE["usage"][:5]:
        app_id = model.APPS[row["app"]]
        task = {"coding-agent": "agent", "customer-chatbot": "answer", "document-batch": "extract",
                "intent-router": "classify", "email-triage": "classify"}[app_id]
        cur.execute("INSERT INTO app (app_id, tenant_id, name, owner, attributes) VALUES (%s,%s,%s,%s,%s) "
                    "ON CONFLICT (app_id) DO UPDATE SET attributes = EXCLUDED.attributes",
                    (app_id, model.TENANTS[row["tenant"]], row["app"], "demo", json.dumps({"task_type": task})))
        cur.execute("INSERT INTO api_key VALUES (%s,%s,%s,NULL) ON CONFLICT DO NOTHING", (row["key"], app_id, T0))
    cur.execute("""INSERT INTO tenant_contract VALUES ('finance','2026-01-01','three_part',4,1500,0.110,'standard')""")
    cur.execute("""INSERT INTO route_policy (policy_id, app_id, task_type, quality_metric, quality_target, allowed_tiers,
                                             deterministic_required, max_latency_ms, can_defer, max_defer_hours, valid_from)
                   VALUES ('rp-email-triage','email-triage','classify','f1',0.92,'{T0,T2}',false,2000,false,0,%s),
                          ('rp-document-batch','document-batch','extract','exact_match',0.95,'{T2,T3}',false,NULL,true,8,%s),
                          ('rp-coding-agent','coding-agent','agent','judge_score',0.85,'{T3,T4}',false,60000,false,0,%s)""",
                (T0, T0, T0))
    _demo_meters(cur, adapters, sim_host)
    for p in DEMO_PRINCIPALS:
        ensure_principal(cur, *p)
    for tid in model.TENANTS.values():                            # the demo has to bill without a manual step
        for source in ("simulator", "gateway", "request_rollup"):
            usage_sources.confirm(cur, tid, source, reason="demo data")
            cur.execute("INSERT INTO usage_source_account VALUES (%s, %s, 'demo-gateway') ON CONFLICT DO NOTHING", (tid, source))


def _demo_meters(cur, adapters: str, sim_host: str) -> None:
    rack, site = model.RACK["rack_id"], model.SITE["site_id"]
    proto = adapters == "protocols"
    if proto:
        ad = [("sim-modbus", "modbus", "M1, M2a, M6 via Modbus TCP (simulator)", {"host": sim_host, "port": 5020}, 60),
              ("sim-redfish-pdu", "redfish", "M2 rack PDU inlets via Redfish (simulator)",
               {"base_url": f"http://{sim_host}:8081", "verify_tls": False}, 60),
              ("sim-snmp-outlets", "snmp", "M2 PDU outlets via SNMP v2c (simulator)",
               {"host": sim_host, "port": 1161, "energy_scale": 0.001}, 60),
              ("sim-redfish-bmc", "redfish", "M3 server BMCs via Redfish (simulator)",
               {"base_url": f"http://{sim_host}:8081", "verify_tls": False}, 30),
              ("sim-dcgm", "dcgm", "M4 GPUs via DCGM exporter (simulator)",
               {"url": f"http://{sim_host}:9400/metrics", "assign_from_label": "pod",
                "deployment_map": {"^llm70b-fp8": "llm70b-fp8", "^slm8b-fp8": "slm8b-fp8"}}, 10)]
    else:
        ad = [("sim-facility", "sim", "M1, M2a, M6 (in-process simulator)", {}, 60),
              ("sim-pdu", "sim", "M2 rack PDUs and outlets (in-process simulator)", {}, 60),
              ("sim-outlets", "sim", "M2 PDU outlets (in-process simulator)", {}, 60),
              ("sim-bmc", "sim", "M3 server BMCs (in-process simulator)", {}, 30),
              ("sim-gpu", "sim", "M4 GPUs (in-process simulator)", {}, 10)]
    for aid, typ, name, cfg, iv in ad:
        cur.execute("INSERT INTO adapter_instance (adapter_id, adapter_type, name, config, interval_s) VALUES (%s,%s,%s,%s,%s)",
                    (aid, typ, name, json.dumps(cfg), iv))
    a_fac, a_pdu, a_out, a_bmc, a_gpu = (x[0] for x in ad)

    def ins(meter_id, level, point, name, adapter, ref, sim_ref, **kw):
        cur.execute("""INSERT INTO meter (meter_id, level, quantity, site_id, rack_id, node_id, gpu_uuid, protocol,
                                          accuracy_class, revenue_grade, name, meter_point, feed, adapter_id, source_ref, attributes)
                       VALUES (%(id)s,%(level)s,%(q)s,%(site)s,%(rack)s,%(node)s,%(gpu)s,%(proto)s,%(acc)s,%(rev)s,%(name)s,
                               %(point)s,%(feed)s,%(adapter)s,%(ref)s,%(attrs)s)""",
                    {"id": meter_id, "level": level, "q": kw.get("quantity", "electric"), "site": kw.get("site"),
                     "rack": kw.get("rack"), "node": kw.get("node"), "gpu": kw.get("gpu"), "proto": kw.get("protocol"),
                     "acc": kw.get("acc"), "rev": kw.get("rev", False), "name": name, "point": point,
                     "feed": kw.get("feed"), "adapter": adapter, "ref": ref if proto else sim_ref,
                     "attrs": json.dumps({"sim_profile": sim_ref})})

    ins("FRA1-M1-INCOMER", "facility", "M1", "Main LV switchboard incomer (hall share)", a_fac,
        "unit=1,addr=0,type=float64,power_addr=4,power_type=float32", "facility",
        site=site, protocol="modbus", acc="IEC 62053-22 class 0.2S", rev=True)
    for f, unit in (("A", 2), ("B", 3)):
        ins(f"R07-M2A-{f}", "busway", "M2a", f"Busway tap-off, feed {f}", a_fac,
            f"unit={unit},addr=0,type=float64,power_addr=4,power_type=float32", f"feed:{f}",
            site=site, rack=rack, feed=f, protocol="modbus", acc="ANSI C12.20 0.5", rev=True)
        ins(f"R07-PDU-{f}", "rack", "M2", f"Rack PDU {f} inlet", a_pdu,
            f"/redfish/v1/PowerEquipment/RackPDUs/{f}/Mains/AC1", f"pdu:{f}",
            site=site, rack=rack, feed=f, protocol="redfish", acc="PDU +/-0.5%")
    for o, oid in (("tor", 1), ("mgmt", 2)):
        ins(f"R07-PDU-A-{o.upper()}", "pdu_outlet", "M2", f"PDU A outlet: {o} switch", a_out,
            f"1.3.6.1.4.1.99999.1.2.{oid},1.3.6.1.4.1.99999.1.3.{oid}", f"outlet:{o}",
            site=site, rack=rack, feed="A", protocol="snmp", acc="PDU +/-1%")
    for i, n in enumerate(model.NODES, start=1):
        ins(f"{n['node_id']}-bmc", "node", "M3", f"BMC {n['node_id']}", a_bmc,
            f"/redfish/v1/Chassis/{n['node_id']}/EnvironmentMetrics", f"node:{n['node_id']}",
            site=site, rack=rack, node=n["node_id"], protocol="redfish", acc="BMC")
        for sl in range(8):
            u = model.gpu_uuid(i, sl)
            ins(f"m4-{u}", "gpu", "M4", f"GPU {sl} of {n['node_id']}", a_gpu, u, f"gpu:{u}",
                site=site, rack=rack, node=n["node_id"], gpu=u, protocol="dcgm", acc="GPU sensor")
    ins("R07-M6-RDHX", "cdu", "M6", "Heat meter, rear-door heat exchanger (demo)", a_fac,
        "unit=4,addr=0,type=float64,power_addr=4,power_type=float32", "heat:rdhx",
        site=site, rack=rack, quantity="thermal", protocol="modbus", acc="EN 1434 class 2")


def backfill(cur, days: float, step_min: int = 5) -> dict:
    """Write simulated history (meters + usage) for the last `days` days, so dashboards are not empty."""
    now = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    now -= dt.timedelta(minutes=now.minute % step_min)
    start = (now - dt.timedelta(days=days)).replace(minute=0)
    cur.execute("SELECT meter_id, attributes->>'sim_profile' AS p FROM meter WHERE attributes ? 'sim_profile'")
    meters = [(r["meter_id"], r["p"]) for r in cur.fetchall()]
    rows, t = [], start
    step = dt.timedelta(minutes=step_min)
    while t < now:
        t1 = t + step
        for mid, p in meters:
            e = model.counter_kwh(p, t1) - model.counter_kwh(p, t)
            pw = max(model.power_kw(p, t), model.power_kw(p, t1)) * 1000
            rows.append((mid, t, t1, round(e, 6), round(e / (step_min / 60) * 1000, 2), round(pw, 2), "measured"))
        t = t1
    with cur.copy("COPY meter_reading (meter_id, ts_start, ts_end, energy_kwh, power_w_avg, power_w_max, quality) FROM STDIN") as cp:
        for r in rows:
            cp.write_row(r)
    for mid, p in meters:
        cur.execute("""INSERT INTO meter_counter_state (meter_id, ts, counter_kwh, power_w) VALUES (%s,%s,%s,%s)
                       ON CONFLICT (meter_id) DO UPDATE SET ts = EXCLUDED.ts, counter_kwh = EXCLUDED.counter_kwh""",
                    (mid, now, model.counter_kwh(p, now), model.power_kw(p, now) * 1000))
    urows, t = 0, start
    while t < now:
        for u in model.usage_minute(t, step_min):
            insert_usage(cur, u, "simulator")
            urows += 1
        t += step
    return {"meter_rows": len(rows), "usage_rows": urows, "start": start.isoformat(), "end": now.isoformat()}


def insert_usage(cur, u: dict, source: str) -> None:
    cur.execute("""INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
                                               input_tokens, cache_write_tokens, cache_read_tokens, output_tokens,
                                               reasoning_tokens, requests, failed_requests, source)
                   VALUES (%(ts_start)s,%(ts_end)s,%(tenant_id)s,%(app_id)s,%(api_key_id)s,%(deployment_id)s,%(route_tier)s,
                           %(input)s,%(cache_write)s,%(cache_read)s,%(output)s,%(reasoning)s,%(requests)s,%(failed)s,%(source)s)
                   ON CONFLICT (ts_start, ts_end, deployment_id, app_id, api_key_id, route_tier, source) DO UPDATE SET
                       input_tokens = EXCLUDED.input_tokens, cache_write_tokens = EXCLUDED.cache_write_tokens,
                       cache_read_tokens = EXCLUDED.cache_read_tokens, output_tokens = EXCLUDED.output_tokens,
                       reasoning_tokens = EXCLUDED.reasoning_tokens, requests = EXCLUDED.requests,
                       failed_requests = EXCLUDED.failed_requests""", {**u, "source": source})
