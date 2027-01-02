"""Integration tests against PostgreSQL: the workbook as the reference, tenant isolation, audit, billing."""
import datetime as dt
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WB = ROOT / "workbook-template" / "Cost_per_Token_Metering_Workbook_v1.5.xlsx"
DAY = dt.date(2026, 12, 1)
T0 = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
T1 = T0 + dt.timedelta(days=1)

# Expected values: the workbook v1.5, recalculated (Cost_Stack, Cost_per_Token, Invoice)
EXPECTED = {"rack_kwh": 530.77, "total_month": 47985.4247833333, "full_per_m": 0.698945552009502,
            "energy_per_m": 0.0415429610533366, "A_per_m": 1.24230142455171, "B_per_m": 0.299806951657123,
            "A_joule": 2.03923997602126, "B_joule": 0.384804363196983, "price_A_output": 1.55287678068964,
            "invoice_engineering_month": 25019.9814407341, "kwh_engineering_month": 8310.58530218283}


@pytest.fixture(scope="module")
def imported(database):
    from ctm import db, seed
    from ctm.workbook.io import import_workbook
    with db.tx(actor="test") as cur:
        res = import_workbook(cur, WB.read_bytes(), DAY)
        seed.ensure_principal(cur, "t-eng", "eng", "tenant_viewer", "engineering", "tok-eng")
        seed.ensure_principal(cur, "t-op", "op", "operator", None, "tok-op")
        return res


def test_allocation_equals_rack_meter(imported):
    assert imported["allocation"]["it_kwh"] == pytest.approx(EXPECTED["rack_kwh"], abs=1e-4)   # NFR-01


def test_costs_equal_workbook(imported):
    from ctm import db
    from ctm.engine import costing
    with db.tx() as cur:
        c = costing.compute(cur, T0, T1)
    rack = c["racks"][0]
    assert rack["total"] * 30 == pytest.approx(EXPECTED["total_month"], rel=1e-9)
    assert rack["full_cost_per_m_eot"] == pytest.approx(EXPECTED["full_per_m"], rel=1e-6)
    assert rack["energy_cost_per_m_eot"] == pytest.approx(EXPECTED["energy_per_m"], rel=1e-6)
    deps = {d["deployment_id"]: d for d in c["deployments"]}
    assert deps["wb-A"]["full_cost_per_m_eot"] == pytest.approx(EXPECTED["A_per_m"], rel=1e-6)
    assert deps["wb-B"]["full_cost_per_m_eot"] == pytest.approx(EXPECTED["B_per_m"], rel=1e-6)
    assert deps["wb-A"]["joule_per_useful_eot"] == pytest.approx(EXPECTED["A_joule"], rel=1e-6)
    assert deps["wb-B"]["joule_per_useful_eot"] == pytest.approx(EXPECTED["B_joule"], rel=1e-6)
    p = {(x["deployment_id"], x["token_class"]): x["price_per_million"] for x in c["price_list"]}
    assert p[("wb-A", "output")] == pytest.approx(EXPECTED["price_A_output"], rel=1e-6)


def test_invoice_equals_workbook_and_is_immutable(imported):
    from ctm import db
    from ctm.engine import billing, costing
    with db.tx() as cur:
        costing.publish_rate_card(cur, costing.compute(cur, T0, T1), "standard", DAY)
        inv = billing.generate(cur, "engineering", DAY, DAY + dt.timedelta(days=1))
    # the workbook bills a month (sample day x 30); lines are rounded to cents per day here
    assert inv["total"] * 30 == pytest.approx(EXPECTED["invoice_engineering_month"], abs=1.0)
    assert sum(line["info_kwh"] for line in inv["lines"]) * 30 == pytest.approx(EXPECTED["kwh_engineering_month"], rel=1e-5)
    with db.tx() as cur:
        tr = billing.trace(cur, inv["invoice_id"])
        billing.finalize(cur, inv["invoice_id"])
    # every line leads back to usage, energy hours and the meter readings with their quality flags
    assert tr["usage_rows"] and tr["energy_hours"]
    assert {r["quality"] for r in tr["meter_readings"]} <= {"measured", "estimated", "gap_filled"}
    assert sum(float(r["energy_kwh"]) for r in tr["meter_readings"] if r["meter_point"] == "M2") > 0
    with pytest.raises(Exception, match="final"):
        with db.tx() as cur:
            cur.execute("UPDATE invoice SET total = 0 WHERE invoice_id = %s", (inv["invoice_id"],))


def test_workbook_roundtrip(imported):
    import io

    import openpyxl

    from ctm import db
    from ctm.workbook.io import export_template, read_inputs
    with db.tx() as cur:
        data = export_template(cur, DAY, "WORKBOOK-R1")
    again = read_inputs(data)
    orig = read_inputs(WB.read_bytes())
    assert sum(h["rack"] for h in again["hours"]) == pytest.approx(sum(h["rack"] for h in orig["hours"]), abs=1e-3)
    assert sum(u["output"] for u in again["usage"]) == sum(u["output"] for u in orig["usage"])
    assert openpyxl.load_workbook(io.BytesIO(data))["Parameters"]["B12"].value == pytest.approx(1.3)


def test_tenant_isolation_and_roles(imported):
    from fastapi.testclient import TestClient

    from ctm.api.main import app
    c = TestClient(app)
    h = {"Authorization": "Bearer tok-eng"}
    r = c.get("/api/v1/usage?group_by=tenant&start=2026-12-01T00:00:00Z&end=2026-12-02T00:00:00Z", headers=h)
    assert r.status_code == 200 and {x["tenant_id"] for x in r.json()["rows"]} == {"engineering"}
    assert c.get("/api/v1/costs", headers=h).status_code == 403
    assert c.post("/api/v1/parameters", json={"key": "facility.pue", "value": 1}, headers=h).status_code == 403
    assert {x["tenant_id"] for x in c.get("/api/v1/invoices", headers=h).json()} <= {"engineering"}
    op = {"Authorization": "Bearer tok-op"}
    assert len({x["tenant_id"] for x in c.get("/api/v1/registry/tenant", headers=op).json()}) == 3
    assert c.get("/api/v1/me").status_code == 401


def test_characteristics_are_validated(imported):
    from fastapi.testclient import TestClient

    from ctm.api.main import app
    c = TestClient(app)
    op = {"Authorization": "Bearer tok-op"}
    ok = c.post("/api/v1/registry/deployment", headers=op, json={"deployment_id": "wb-A", "kind": "llm",
                                                                  "attributes": {"context_window": 8192, "quantization": "FP8"}})
    assert ok.status_code == 200, ok.text
    bad = c.post("/api/v1/registry/deployment", headers=op, json={"deployment_id": "wb-A", "kind": "llm",
                                                                   "attributes": {"quantization": "FP3"}})
    assert bad.status_code == 422
    new = c.post("/api/v1/registry/characteristic_def", headers=op, json={"key": "carbon_label", "entity": "deployment",
                                                                          "label_en": "Carbon label", "datatype": "text"})
    assert new.status_code == 200
    ok2 = c.post("/api/v1/registry/deployment", headers=op, json={"deployment_id": "wb-A", "kind": "llm",
                                                                   "attributes": {"carbon_label": "B"}})
    assert ok2.status_code == 200


def test_audit_chain_and_append_only(imported):
    from fastapi.testclient import TestClient

    from ctm import db
    from ctm.api.main import app
    r = TestClient(app).get("/api/v1/audit/verify", headers={"Authorization": "Bearer tok-op"}).json()
    assert r["valid"] and r["entries"] > 10
    with pytest.raises(Exception, match="append-only"):
        with db.tx() as cur:
            cur.execute("DELETE FROM audit_log")


def test_demo_collector_cycle(database):
    """The in-process simulator adapters: two collector cycles produce readings and the worker allocates them."""
    import time

    from ctm import db, seed
    from ctm.collector import Collector
    from ctm.worker import Worker
    with db.tx() as cur:
        seed.seed_demo(cur, adapters="sim")
        cur.execute("UPDATE adapter_instance SET interval_s = 1")
    col = Collector()
    col.cycle()
    time.sleep(1.2)
    col.cycle()
    with db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM meter_reading mr JOIN meter m USING (meter_id) WHERE m.adapter_id LIKE 'sim-%'")
        assert cur.fetchone()["n"] >= 40
    out = Worker().run_once()
    assert out["allocate"]["rows"] >= 2
    for aid in list(col.instances):
        col._release(aid)
