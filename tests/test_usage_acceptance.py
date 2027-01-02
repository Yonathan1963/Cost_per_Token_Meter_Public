"""F-01 acceptance: energy, cost, tariffs, database boundary, concurrency and upgrade.

The IDs are cases of docs/remediation/regression/F-01/F-01-TEST-MATRIX.md. Expected values come from
its independent oracle, not from the application.
"""
import datetime as dt
import io
import itertools
import pathlib
import uuid

import openpyxl
import psycopg
import pytest
from test_usage_basis import HOUR, NS, World, money

ROOT = pathlib.Path(__file__).resolve().parents[1]
MINUTE = {"a": 5, "b": 15, "c": 25, "d": 35}
CLASSES = ("input", "cache_write", "cache_read", "output", "reasoning")
_hours = itertools.count()


class Metered(World):
    """A world with its own hour, one rack and a meter: 10 kWh IT x PUE 1.2 = 12 facility kWh."""

    def __init__(self, energy_price=20 / 12, fixed_per_hour=80):
        super().__init__()
        n = next(_hours)
        self.day = dt.date(2026, 10, 5) + dt.timedelta(days=n // 20)
        self.t = dt.datetime(2026, 10, 5, tzinfo=dt.timezone.utc) + (n // 20 * 24 + n % 20) * HOUR
        i, end = self.id, self.t + HOUR
        with self.db.tx(actor="test") as cur:
            cur.execute("INSERT INTO site (site_id, name) VALUES (%s, 's')", (f"s-{i}",))
            cur.execute("INSERT INTO rack (rack_id, site_id, contracted_kw) VALUES (%s, %s, 50)", (f"r-{i}", f"s-{i}"))
            cur.execute("INSERT INTO node (node_id, rack_id, gpu_count) VALUES (%s, %s, 1)", (f"n-{i}", f"r-{i}"))
            cur.execute("INSERT INTO gpu (gpu_uuid, node_id) VALUES (%s, %s)", (f"g-{i}", f"n-{i}"))
            cur.execute("INSERT INTO gpu_assignment (gpu_uuid, deployment_id, ts_start) VALUES (%s, %s, '2026-01-01')",
                        (f"g-{i}", self.dep))
            for level, node in (("rack", None), ("node", f"n-{i}")):
                cur.execute("INSERT INTO meter (meter_id, level, site_id, rack_id, node_id) VALUES (%s, %s, %s, %s, %s)",
                            (f"{level}-{i}", level, f"s-{i}", f"r-{i}", node))
                cur.execute("INSERT INTO meter_reading (meter_id, ts_start, ts_end, energy_kwh, power_w_max) "
                            "VALUES (%s, %s, %s, 10, 10000)",
                            (f"{level}-{i}", self.t, end))
            for key, value in (("price.energy_per_kwh", energy_price), ("price.grid_per_kwh", 0), ("price.tax_per_kwh", 0),
                               ("price.demand_per_kw_month", 0), ("facility.pue", 1.2)):
                cur.execute("INSERT INTO parameter (key, scope, valid_from, value) VALUES (%s, %s, '2026-01-01', %s)",
                            (key, f"site:s-{i}", value))
            cur.execute("INSERT INTO cost_pool (month, rack_id, item, amount) VALUES ('2026-10-01', %s, 'software', %s)",
                        (f"r-{i}", fixed_per_hour * 720))
            for day, margin in (("2026-10-05", 0.20), ("2026-10-31", 0.25)):
                cur.execute("INSERT INTO parameter (key, valid_from, value) VALUES ('billing.margin', %s, %s) ON CONFLICT DO NOTHING",
                            (day, margin))

    def deliver(self, gateway, requests, *, order="GR", size=50, sizes=None, failed="", confirm=True, mode="event_identity"):
        """Send both feeds in the given order under a policy. sizes: tokens of all classes per event."""
        def tokens(e):
            return sizes[e] if sizes else {"output": size}

        def total(ids, c):
            return sum(tokens(e).get(c, 0) for e in ids)
        start = self.t

        def send_gateway():
            events = [{**self.event(e, MINUTE[e], start=start, status="error" if e in failed else "ok"), "output": 0, **tokens(e)}
                      for e in gateway]
            self.aggregate(total(gateway, "output"), len(gateway), start=start, failed=sum(e in failed for e in gateway),
                           record_id=f"g-{self.id}", event_namespace=NS, events=events,
                           **{c: total(gateway, c) for c in CLASSES if c != "output"})

        def send_requests():
            self.requests([{"id": e, "status": "error" if e in failed else "ok", **tokens(e)} for e in requests])
        if mode:
            self.policy(mode, ["request_rollup"], start=start, end=start + HOUR)
        for feed in order:
            (send_gateway if feed == "G" else send_requests)()
        if confirm:
            for source, ids in (("gateway", gateway), ("request_rollup", requests)):
                self.complete(source, total(ids, "output"), len(ids), start=start, failed=sum(e in failed for e in ids),
                              **{c: total(ids, c) for c in CLASSES if c != "output"})

    def requests(self, items, expect=200, **scope):
        return self.call("POST", "/ingest/requests", expect=expect, requests=[
            {"request_id": f"{x['id']}-{self.id}",
             "ts": (self.t + dt.timedelta(minutes=x.get("minute", MINUTE.get(x["id"], 0)))).isoformat(),
             "status": x.get("status", "ok"), **{f"{c}_tokens": x.get(c, 0) for c in CLASSES}, **self.scope(), **scope} for x in items])

    def compute(self):
        from ctm.engine import allocation, costing
        with self.db.tx(actor="test") as cur:
            allocation.allocate(cur, self.t, self.t + HOUR, actor="test")
            return costing.compute(cur, self.t, self.t + HOUR)

    def publish(self, expect=200):
        return self.call("POST", "/costs/rate-card", "finance", expect, start=self.t.isoformat(), end=(self.t + HOUR).isoformat(),
                         valid_from=str(self.day))

    def contract(self, tenant=None):
        with self.db.tx(actor="test") as cur:
            cur.execute("""INSERT INTO tenant_contract (tenant_id, valid_from, tariff, reserved_gpus, capacity_fee_per_gpu_month,
                                                        base_energy_price_per_kwh) VALUES (%s, '2026-01-01', 'three_part', 1, 30, 0.10)""",
                        (tenant or self.tenant,))

    def neighbour(self, output):
        """Another tenant with its own usage on the same deployment."""
        tenant, app, key = (f"{x}2-{self.id}" for x in "tak")
        from ctm.engine import locks
        with self.db.tx(actor="test") as cur:
            locks.basis(cur)
            self.add_tenant(cur, tenant, app, key)
            self.confirm(cur, tenant)
        self.call("POST", "/ingest/usage", records=[{
            "ts_start": self.t.isoformat(), "ts_end": (self.t + HOUR).isoformat(), "output": output, "requests": 1,
            "api_key_id": key, "deployment_id": self.dep}])
        return tenant

    def sql(self, query, args=(), role="system", tenant_id=None):
        with self.db.tx(role=role, tenant_id=tenant_id, actor="test") as cur:
            cur.execute(query, args)
            return cur.fetchall() if cur.description else cur.rowcount

    def period(self):
        return f"start={self.t:%Y-%m-%dT%H:%M:%SZ}&end={self.t + HOUR:%Y-%m-%dT%H:%M:%SZ}"


@pytest.fixture
def m(database):
    return Metered()


# ------------------------------------------------------------------ X01, X02: energy and the three-part tariff
def test_x01_energy_is_shared_by_unique_usage(m):
    m.deliver("ab", "bc")
    other = m.neighbour(150)
    invoices = [m.invoice(t) for t in (m.tenant, other)]
    assert [sum(x["info_kwh"] for x in i["lines"]) for i in invoices] == [pytest.approx(6, abs=1e-6)] * 2
    assert [i["total"] for i in invoices] == [money(0.15)] * 2
    m.complete("gateway", 0, 0, start=m.t, state="invalidated")
    from ctm.engine import billing
    from ctm.engine.usage_basis import UnresolvedUsage
    for i in invoices:
        with pytest.raises(UnresolvedUsage), m.db.tx(actor="test") as cur:
            billing.finalize(cur, i["invoice_id"])


def test_x02_three_part_tariff(database):
    m = Metered(energy_price=0.15)
    m.contract()
    m.deliver("ab", "bc")
    m.neighbour(150)
    inv = m.invoice()
    assert {x["line_type"]: x["amount"] for x in inv["lines"]} == {"capacity": 1.00, "usage": 0.15, "energy_adjustment": 0.30}
    assert inv["total"] == money(1.45)


# ------------------------------------------------------------------ X03: all classes and failures equal a one-feed control
def test_x03_equals_a_canonical_single_feed(database):
    sizes = {e: {c: 1000 * (i + 1) + 10 * j for j, c in enumerate(CLASSES)} for i, e in enumerate("abc")}
    both, control = Metered(), Metered()
    both.deliver("ab", "bc", sizes=sizes, failed="b")
    control.requests([{"id": e, "status": "error" if e == "b" else "ok", **sizes[e]} for e in "abc"])
    seen = []
    for m in (both, control):
        c = m.compute()
        m.publish()
        inv = m.invoice()
        with m.db.tx(actor="test") as cur:
            from ctm.engine import billing
            usage = billing.trace(cur, inv["invoice_id"])
        rows = next(v for v in usage.values() if isinstance(v, list) and v and "failed_requests" in v[0])
        (d,), (t,) = c["deployments"], c["tools"]
        seen.append({
            "quantities": {c_: sum(r[f"{c_}_tokens"] for r in rows) for c_ in CLASSES},
            "requests": (sum(r["requests"] for r in rows), sum(r["failed_requests"] for r in rows)),
            "cost": [d[k] for k in ("useful_eot", "facility_kwh", "full_cost", "full_cost_per_m_eot")] + [t["useful_eot"]],
            "lines": [(x["token_class"], x["quantity"], x["unit_price_per_million"], x["amount"]) for x in inv["lines"]]})
    assert seen[0] == seen[1]
    assert seen[0]["requests"] == (3, 1) and seen[0]["quantities"] == {c: sum(s[c] for s in sizes.values()) for c in CLASSES}


# ------------------------------------------------------------------ X12, X13, X15: cost, prices and every surface
@pytest.mark.parametrize("order", ["GR", "RG"])
@pytest.mark.parametrize("requests,eot,unit,output,input_", [
    ("ab", 1_000_000, 100, 120, 24), ("bc", 1_500_000, 200 / 3, 80, 16), ("cd", 2_000_000, 50, 60, 12)])
def test_x12_x13_x15_costs_prices_and_surfaces(database, requests, eot, unit, output, input_, order):
    m = Metered()
    m.deliver("ab", requests, order=order, size=500_000)
    for _ in range(2):                                                            # the second round is a recalculation
        c = m.compute()
        (rack,), (dep,), (tool,) = c["racks"], c["deployments"], c["tools"]
        for level in (rack, dep, tool, c["summary"]):
            assert level["useful_eot"] == eot
            assert level["full_cost_per_m_eot"] == pytest.approx(unit, rel=1e-9)
            assert level["facility_kwh"] == pytest.approx(12, abs=1e-6)
        assert rack["total"] == pytest.approx(100, rel=1e-9) and dep["full_cost"] == pytest.approx(100, rel=1e-9)
        assert tool["energy_cost"] + tool["fixed_cost"] == pytest.approx(100, rel=1e-9)
        assert tool["requests"] == eot // 500_000
        m.publish()
        prices = m.sql("SELECT token_class, price_per_million::text AS p FROM rate_card WHERE deployment_id = %s AND valid_from = %s",
                       (m.dep, m.day))
        assert len(prices) == 5
        assert {r["token_class"]: r["p"] for r in prices} | {"output": f"{output}.000000", "input": f"{input_}.000000"} \
            == {r["token_class"]: r["p"] for r in prices}
        inv = m.invoice()
        assert [(x["quantity"], x["unit_price_per_million"], x["amount"]) for x in inv["lines"]] == [(eot, output, 120.0)]

    # X15: the same numbers at every surface
    own = f"{m.period()}&group_by=app"
    (row,) = m.call("GET", f"/usage?{own}", "viewer")["rows"]
    assert (float(row["useful_eot"]), int(row["requests"])) == (eot, eot // 500_000)
    assert float(row["facility_kwh"]) == pytest.approx(12, abs=1e-6)
    (shown,) = m.call("GET", f"/costs?{m.period()}", "finance")["deployments"]
    assert shown["full_cost_per_m_eot"] == pytest.approx(unit, rel=1e-9)
    stored = m.sql("SELECT quantity, amount::text AS a FROM invoice_line WHERE invoice_id = %s", (inv["invoice_id"],))
    assert stored == [{"quantity": eot, "a": "120.00"}]
    traced = m.call("GET", f"/invoices/{inv['invoice_id']}/trace", "viewer")
    rows = next(v for v in traced.values() if isinstance(v, list) and v and "output_tokens" in v[0])
    assert [(r["output_tokens"], r["basis"]) for r in rows] == [(eot, "event_identity")]
    book = m.client.get(f"/api/v1/export/flat?{m.period()}", headers={"Authorization": f"Bearer finance-{m.id}"})
    sheets = openpyxl.load_workbook(io.BytesIO(book.content))

    def cells(name):
        head, *body = sheets[name].iter_rows(values_only=True)
        return [dict(zip(head, r, strict=True)) for r in body]
    assert [(r["output_tokens"], r["requests"], r["useful_eot"]) for r in cells("Token_Usage")] == [(eot, eot // 500_000, eot)]
    assert [r["facility_kwh"] for r in cells("Allocation")] == [pytest.approx(12, abs=1e-6)]
    assert [r["full_cost_per_m_eot"] for r in cells("Cost_per_Deployment")] == [pytest.approx(unit, rel=1e-9)]


def test_x12_owner_control_and_confirmed_zero(database):
    owner, idle = Metered(), Metered()
    owner.policy("single_source", ["request_rollup"], start=owner.t, end=owner.t + HOUR)
    owner.aggregate(1_500_000, 3, start=owner.t)
    owner.complete("gateway", 1_500_000, 3, start=owner.t)
    assert owner.compute()["summary"]["full_cost_per_m_eot"] == pytest.approx(200 / 3, rel=1e-9)
    idle.policy("single_source", ["request_rollup"], start=idle.t, end=idle.t + HOUR)
    idle.complete("gateway", 0, 0, start=idle.t)
    c = idle.compute()
    assert (c["summary"]["total_cost"], c["summary"]["facility_kwh"]) == (pytest.approx(100, rel=1e-9), pytest.approx(12, abs=1e-6))
    assert c["deployments"][0]["full_cost_per_m_eot"] is None and c["price_list"] == []


def test_x15_removed_evidence_stops_invoice_and_prices(m):
    m.deliver("ab", "bc", size=500_000)
    m.publish()
    m.complete("request_rollup", 0, 0, start=m.t, state="invalidated")
    m.publish(expect=422)
    body = {"tenant_id": m.tenant, "period_start": str(m.day), "period_end": str(m.day + dt.timedelta(days=1))}
    assert "FEED_INCOMPLETE" in m.call("POST", "/invoices", "finance", 422, **body)["detail"]
    assert m.call("GET", f"/usage?{m.period()}&group_by=app", "viewer")["rows"] == []
    m.complete("request_rollup", 1_000_000, 2, start=m.t)
    assert m.call("POST", "/invoices", "finance", **body)["total"] == money(120)


# ------------------------------------------------------------------ X11: both modes, both tariffs, both orders
@pytest.mark.parametrize("mode,tokens", [("event_identity", 150), ("single_source", 100)])
@pytest.mark.parametrize("three_part", [False, True])
def test_x11_delivery_order_changes_nothing(database, mode, tokens, three_part):
    lines = []
    for order in ("GR", "RG"):
        m = Metered(energy_price=0.15)
        if three_part:
            m.contract()
        m.deliver("ab", "bc", order=order, mode=mode)
        inv = m.invoice()
        lines.append([(x["line_type"], x["quantity"], x["amount"], x["info_kwh"]) for x in inv["lines"]])
        (used,) = m.basis()
        assert used["policy_id"] and used["basis"] == mode and used["output_tokens"] == tokens
    assert lines[0] == lines[1]


# ------------------------------------------------------------------ X14: publication
def test_x14_stale_result_and_mixed_batch_publish_nothing(database):
    from ctm.engine import costing
    from ctm.engine.usage_basis import UnresolvedUsage
    m = Metered()
    m.neighbour(1_000_000)
    old = m.compute()
    m.publish()
    card = "SELECT * FROM rate_card WHERE deployment_id = %s ORDER BY token_class, valid_from"
    before = m.sql(card, (m.dep,))
    m.aggregate(1_000_000, 2, start=m.t)                                          # the result in hand is outdated now
    m.compute()
    with pytest.raises(UnresolvedUsage, match="compute them again"), m.db.tx(actor="test") as cur:
        costing.publish_rate_card(cur, old, "standard", m.day)
    forged = m.compute()
    forged["price_list"][0]["price_per_million"] += 1
    with pytest.raises(UnresolvedUsage, match="compute them again"), m.db.tx(actor="test") as cur:
        costing.publish_rate_card(cur, forged, "standard", m.day)
    m.requests([{"id": "a", "output": 5}])                                        # one ambiguous scope holds the deployment
    m.publish(expect=422)
    assert m.sql(card, (m.dep,)) == before
    fresh = Metered()                                                             # another deployment is not affected
    fresh.neighbour(1_000_000)
    assert fresh.compute() and fresh.publish()["prices"] == 5


def test_x14_period_within_an_hour_can_be_published(m):
    m.aggregate(1_000_000, 2, start=m.t, end=m.t + HOUR / 2)
    m.aggregate(1_000_000, 2, start=m.t + HOUR / 2, end=m.t + HOUR)
    m.compute()
    r = m.call("POST", "/costs/rate-card", "finance", start=(m.t - HOUR / 4).isoformat(), end=(m.t + HOUR / 4).isoformat(),
               valid_from=str(m.day))
    assert len([p for p in r["price_list"] if p["deployment_id"] == m.dep]) == 5
    r = m.call("POST", "/costs/rate-card", "finance", start=(m.t + HOUR / 4).isoformat(), end=(m.t + HOUR).isoformat(),
               valid_from=str(m.day))
    assert r["prices"] == 0                                                       # the hour does not start in this period


# ------------------------------------------------------------------ X07, X06: two sessions
def test_x07_late_usage_before_and_after_the_final_commit(m):
    from ctm.engine import allocation, billing
    m.aggregate(100, 2, start=m.t)
    draft = m.invoice()["invoice_id"]
    with m.db.tx(actor="late") as other:                                          # writes first, commits after the check
        other.execute("""INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, output_tokens,
                                                     requests, source)
                         VALUES (%s, %s, %s, %s, %s, %s, 50, 1, 'gateway')""",
                      (m.t + HOUR, m.t + 2 * HOUR, m.tenant, m.app, m.key, m.dep))
        with m.db.tx(actor="test") as cur:
            billing.finalize(cur, draft)
    final = m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,))
    with m.db.tx(actor="worker") as cur:
        assert allocation.catch_up(cur, m.t + 3 * HOUR, actor="worker")["hours"] >= 1
    assert m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,)) == final
    assert len(m.sql("SELECT 1 FROM alert WHERE kind = 'late_usage' AND entity = %s", (draft,))) == 1


def test_x07_usage_that_commits_during_finalization_stops_it(m, monkeypatch):
    from ctm.engine import billing
    m.aggregate(100, 2, start=m.t)
    draft = m.invoice()["invoice_id"]
    settle = billing._settle

    def meanwhile(*args):
        settle(*args)
        m.aggregate(150, 3, start=m.t)
    monkeypatch.setattr(billing, "_settle", meanwhile)
    with pytest.raises(billing.BillingError, match="while the invoice was being closed"), m.db.tx(actor="test") as cur:
        billing.finalize(cur, draft)
    assert m.sql("SELECT status FROM invoice WHERE invoice_id = %s", (draft,)) == [{"status": "draft"}]


def test_x06_two_sessions_send_different_facts(m):
    from concurrent.futures import ThreadPoolExecutor
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    with ThreadPoolExecutor(2) as pool:
        sent = list(pool.map(lambda n: m.identified([m.event("a", 5, n, start=m.t)], start=m.t), (50, 60)))
    assert sorted(x["accepted"] for x in sent) == [0, 1]
    for total in (50, 60):
        m.complete("gateway", total, 1, start=m.t)
        m.complete("request_rollup", 0, 0, start=m.t)
        m.held("DELIVERY_CONFLICT")


# ------------------------------------------------------------------ X08: interruption
def test_x08_interrupted_delivery_leaves_nothing_and_can_be_repeated(m):
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    good = {"ts_start": m.t.isoformat(), "ts_end": (m.t + HOUR).isoformat(), "output": 100, "requests": 2, "source": "gateway", **m.scope(),
            "record_id": f"r-{m.id}", "event_namespace": NS, "events": [m.event(e, MINUTE[e], start=m.t) for e in "ab"]}
    m.call("POST", "/ingest/usage", expect=422, records=[good, {**good, "record_id": "x", "events": [{"ts": "broken"}]}])
    assert m.sql("SELECT 1 FROM usage_observation WHERE tenant_id = %s", (m.tenant,)) == []
    m.requests([{"id": e, "output": 50} for e in "bc"])
    m.complete("request_rollup", 100, 2, start=m.t)
    m.held("FEED_INCOMPLETE")
    m.call("POST", "/ingest/usage", records=[good])
    m.complete("gateway", 100, 2, start=m.t)
    assert m.invoice()["total"] == money(0.15)


# ------------------------------------------------------------------ X09, X04, X05: the database boundary
def test_x09_direct_sql_cannot_finalize_undecided_usage(m):
    m.aggregate(100, 2, start=m.t)
    draft = m.invoice()["invoice_id"]
    final = "UPDATE invoice SET status = 'final', finalized_at = now() WHERE invoice_id = %s"
    m.requests([{"id": "a", "output": 50}])                                       # not judged yet
    with pytest.raises(psycopg.Error, match="held or not judged"):
        m.sql(final, (draft,), role="finance")
    m.held("AMBIGUOUS_SOURCES")                                                   # judged, but held
    with pytest.raises(psycopg.Error, match="held or not judged"):
        m.sql(final, (draft,), role="finance")
    with pytest.raises(psycopg.Error, match="held or not judged"):
        m.sql("""INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status) VALUES (%s, %s, %s, %s, 'final')""",
              (f"x-{m.id}", m.tenant, m.day, m.day + dt.timedelta(days=1)), role="finance")
    with pytest.raises(psycopg.Error, match="may not finalize"):
        m.sql(final, (draft,), role="tenant_admin", tenant_id=m.tenant)
    m.policy("single_source", ["request_rollup"], start=m.t, end=m.t + HOUR)
    m.complete("gateway", 100, 2, start=m.t)
    m.compute()
    with pytest.raises(psycopg.Error, match="create the draft again"):            # decided, but the draft is older
        m.sql(final, (draft,), role="finance")
    m.invoice()
    assert m.sql(final, (draft,), role="finance") == 1


@pytest.mark.parametrize("role", ["ingest", "auditor", "tenant_admin", "tenant_viewer"])
def test_x09_restricted_roles_cannot_edit_the_basis(m, role):
    m.aggregate(100, 2, start=m.t)
    m.invoice()
    before, tenant = m.basis(), m.tenant if role.startswith("tenant") else None
    for table in ("billable_usage_interval", "usage_hold", "usage_change", "usage_source_policy", "usage_coverage"):
        assert m.sql(f"DELETE FROM {table}", role=role, tenant_id=tenant) == 0
    assert m.sql("UPDATE billable_usage_interval SET output_tokens = 1", role=role, tenant_id=tenant) == 0
    assert m.basis() == before


def test_x04_the_same_event_id_in_two_tenants_is_two_events(database):
    one, two = Metered(), Metered()
    for m in (one, two):
        m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
        m.aggregate(50, 1, start=m.t, record_id="same", event_namespace=NS, events=[
            {"event_id": "same", "ts": m.t.isoformat(), "output": 50, "status": "ok"}])
        m.complete("gateway", 50, 1, start=m.t)
        m.complete("request_rollup", 0, 0, start=m.t)
    assert [m.invoice()["total"] for m in (one, two)] == [money(0.05)] * 2


# ------------------------------------------------------------------ E11 for single requests
def test_e11_changed_request_is_held_until_it_is_decided(m):
    m.requests([{"id": "a", "output": 50}])
    assert m.requests([{"id": "a", "output": 50}]) == {"accepted": 1}             # a plain retry
    assert m.invoice()["total"] == money(0.05)
    answer = m.requests([{"id": "a", "output": 80}])
    assert answer == {"accepted": 0, "conflicts": [f"a-{m.id}"]}
    m.held("DELIVERY_CONFLICT")
    (c,) = [c for c in m.call("GET", "/usage/conflicts", "auditor") if c["tenant_id"] == m.tenant]
    m.call("GET", "/usage/conflicts", "viewer", 403)
    m.call("POST", f"/usage/conflicts/{c['conflict_id']}", "operator", 422, decision="keep", reason=" ")
    m.call("POST", f"/usage/conflicts/{c['conflict_id']}", "operator", decision="replace", reason="first count was partial")
    assert m.invoice()["total"] == money(0.08)
    m.requests([{"id": "a", "output": 50}])                                       # the old content again is a new contradiction
    m.held("DELIVERY_CONFLICT")
    (c,) = [c for c in m.call("GET", "/usage/conflicts", "auditor") if c["tenant_id"] == m.tenant]
    m.call("POST", f"/usage/conflicts/{c['conflict_id']}", "operator", decision="keep", reason="known retry")
    m.requests([{"id": "a", "output": 50}])                                       # decided once
    assert m.invoice()["total"] == money(0.08)


def test_e11_request_id_of_another_tenant_is_never_dropped_silently(database):
    one, two = Metered(), Metered()
    one.requests([{"id": "a", "output": 50}])
    stolen = {"request_id": f"a-{one.id}", "ts": two.t.isoformat(), "status": "ok", "output_tokens": 70, **two.scope()}
    assert two.call("POST", "/ingest/requests", requests=[stolen])["accepted"] == 0
    two.held("DELIVERY_CONFLICT")
    assert one.invoice()["total"] == money(0.05)
    (c,) = [c for c in two.call("GET", "/usage/conflicts", "auditor") if c["tenant_id"] == two.tenant]
    two.call("POST", f"/usage/conflicts/{c['conflict_id']}", "operator", 422, decision="replace", reason="x")


# ------------------------------------------------------------------ E05-E07: evidence variants
@pytest.mark.parametrize("change", [{"output": 60}, {"output": 0, "reasoning": 50}, {"minute": 16}, {"status": "error"}, {"key": None}])
def test_e06_one_changed_fact_holds_the_event(m, change):
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    m.identified([m.event("b", 15, start=m.t)], start=m.t)
    x = {"id": "b", "output": 50, **change}
    m.requests([x], **({"api_key_id": None, "tenant_id": m.tenant, "app_id": m.app} if "key" in change else {}))
    m.complete("gateway", 50, 1, start=m.t)
    ours = "key" not in change
    m.complete("request_rollup", x["output"] if ours else 0, int(ours), start=m.t, reasoning=x.get("reasoning", 0),
               failed=int(x.get("status") == "error"))
    m.held("EVENT_CONFLICT" if ours else "AMBIGUOUS_SOURCES")


@pytest.mark.parametrize("members", ["abb", "a", "ac", "abc", "ids only"])
def test_e07_manifest_must_match_the_aggregate(m, members):
    """AB is 100 tokens in 2 requests: duplicate, omit, substitute (equal totals), add a member, IDs without tokens."""
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    ids, size = ("ab", 0) if members == "ids only" else (members, 50)
    events = [m.event(e, MINUTE[e], size, start=m.t) for e in ids]
    r = m.client.post("/api/v1/ingest/usage", headers={"Authorization": f"Bearer ingest-{m.id}"}, json={"records": [{
        "ts_start": m.t.isoformat(), "ts_end": (m.t + HOUR).isoformat(), "output": 100, "requests": 2, "source": "gateway", **m.scope(),
        "record_id": f"r-{m.id}", "event_namespace": NS, "events": events}]})
    m.requests([{"id": "b", "output": 50}])
    m.complete("gateway", 100, 2, start=m.t)
    m.complete("request_rollup", 50, 1, start=m.t)
    if members == "ac":                                                           # only the producer knows that c is not b
        assert m.invoice()["total"] == money(0.15)
    else:
        assert r.status_code in (200, 422)
        m.held("not billable yet")


# ------------------------------------------------------------------ S07, S08: scope and boundary
def test_s07_aggregate_across_an_owner_change_is_held(m):
    half = m.t + HOUR / 2
    m.policy("single_source", ["other"], start=m.t, end=half)
    m.policy("single_source", ["gateway"], start=half, end=m.t + HOUR, primary="other")
    m.aggregate(100, 2, start=m.t)
    m.complete("gateway", 100, 2, start=m.t, ts_end=half.isoformat())
    m.complete("other", 0, 0, start=half, ts_end=(m.t + HOUR).isoformat())
    m.held("AMBIGUOUS_INTERVAL")


@pytest.mark.parametrize("dimension", ["app", "deployment", "key", "tier", "no key"])
def test_s08_a_policy_applies_to_its_exact_scope_only(m, dimension):
    m.policy("single_source", ["request_rollup"], start=m.t, end=m.t + HOUR)
    m.complete("gateway", 0, 0, start=m.t)
    app, key, dep = f"a3-{m.id}", f"k3-{m.id}", f"d3-{m.id}"
    with m.db.tx(actor="test") as cur:
        cur.execute("INSERT INTO app (app_id, tenant_id, name) VALUES (%s, %s, 'x')", (app, m.tenant))
        cur.execute("INSERT INTO api_key (api_key_id, app_id) VALUES (%s, %s)", (key, app if dimension == "app" else m.app))
        cur.execute("INSERT INTO deployment (deployment_id, model_name, valid_from) VALUES (%s, 'm', '2026-01-01')", (dep,))
    scope = {"app": {"api_key_id": key}, "key": {"api_key_id": key}, "deployment": {"deployment_id": dep}, "tier": {"route_tier": "T1"},
             "no key": {"api_key_id": None, "tenant_id": m.tenant, "app_id": m.app}}[dimension]
    m.aggregate(50, 1, start=m.t, **scope)
    m.requests([{"id": "a", "output": 50}], **scope)
    m.held("AMBIGUOUS_SOURCES")


# ------------------------------------------------------------------ X10: upgrade
def test_x10_upgrade_keeps_finals_and_rolls_back_as_a_whole(database):
    from conftest import SCHEMA, TEST_URL
    files = sorted((ROOT / "db" / "migrations").glob("*.sql"))
    schema = f"{SCHEMA}_up_{uuid.uuid4().hex[:6]}"
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
        try:
            c.execute(f"SET search_path = {schema}, {SCHEMA}")                    # the second one holds the extensions
            for f in files[:4]:
                c.execute(f.read_text(encoding="utf-8"))
            c.execute("SELECT set_config('ctm.role', 'system', false)")
            c.execute("""INSERT INTO tenant (tenant_id, name) VALUES ('t', 't');
                INSERT INTO app (app_id, tenant_id, name) VALUES ('a', 't', 'a');
                INSERT INTO deployment (deployment_id, model_name, valid_from) VALUES ('d', 'm', '2026-01-01');
                INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, deployment_id, output_tokens, requests, source) VALUES
                    ('2026-11-01 10:00Z', '2026-11-01 11:00Z', 't', 'a', 'd', 100, 2, 'gateway'),
                    ('2026-11-01 10:00Z', '2026-11-01 11:00Z', 't', 'a', 'd', 100, 2, 'request_rollup'),
                    ('2026-11-02 10:00Z', '2026-11-02 11:00Z', 't', 'a', 'd', 100, 2, 'gateway');
                INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, total) VALUES
                    ('final', 't', '2026-11-01', '2026-11-02', 'draft', 0.20), ('draft', 't', '2026-11-01', '2026-11-03', 'draft', 0.30);
                INSERT INTO invoice_line (invoice_id, line_no, deployment_id, token_class, quantity, amount)
                    VALUES ('final', 1, 'd', 'output', 200, 0.20);
                UPDATE invoice SET status = 'final' WHERE invoice_id = 'final'""")
            stored = """SELECT i.status, i.total, i.finalized_at, l.* FROM invoice i JOIN invoice_line l USING (invoice_id)
                        WHERE invoice_id = 'final'"""
            old = c.execute(stored).fetchall()
            tables = "SELECT count(*) FROM pg_class WHERE relnamespace = %s::regnamespace"
            count = c.execute(tables, (schema,)).fetchone()
            with pytest.raises(psycopg.errors.DivisionByZero), c.transaction():
                for f in files[4:]:
                    c.execute(f.read_text(encoding="utf-8"))
                c.execute("SELECT 1/0")
            assert c.execute(tables, (schema,)).fetchone() == count
            for f in files[4:]:
                with c.transaction():
                    c.execute(f.read_text(encoding="utf-8"))
            assert c.execute(stored).fetchall() == old
            assert c.execute("SELECT reason, count(*) FROM usage_hold GROUP BY 1").fetchall() == [("AMBIGUOUS_SOURCES", 1)]
            assert c.execute("SELECT ts_start::date::text FROM billable_usage_interval").fetchall() == [("2026-11-02",)]
            with pytest.raises(psycopg.Error, match="held or not judged"):
                c.execute("UPDATE invoice SET status = 'final' WHERE invoice_id = 'draft'")
        finally:
            c.execute(f"DROP SCHEMA {schema} CASCADE")


# ------------------------------------------------------------------ published prices (limit 3)
def alerts(m):
    from ctm.engine import costing
    with m.db.tx(actor="worker") as cur:
        cur.execute("UPDATE rate_card_source SET checked_at = CASE WHEN period_start <> %s THEN 'infinity'::timestamptz END", (m.t,))
        costing.check_rate_cards(cur, dt.datetime.now(dt.timezone.utc))
        cur.execute("SELECT message, acknowledged FROM alert WHERE kind = 'stale_rate_card' AND message LIKE %s", (f"%{m.dep}/%",))
        return cur.fetchall()


@pytest.mark.parametrize("change", ["usage", "energy", "cost"])
def test_a_rate_card_that_no_longer_fits_raises_an_alert(m, change):
    m.aggregate(100_000, 2, start=m.t)
    m.compute()
    m.publish()
    assert alerts(m) == []
    price = m.sql("SELECT price_per_million FROM rate_card WHERE deployment_id = %s ORDER BY 1", (m.dep,))
    if change == "usage":
        m.aggregate(200_000, 4, start=m.t)
    elif change == "energy":
        m.sql("UPDATE meter_reading SET energy_kwh = 15 WHERE meter_id LIKE %s", (f"%-{m.id}",))
    else:
        m.sql("UPDATE cost_pool SET amount = amount * 2 WHERE rack_id = %s", (f"r-{m.id}",))
    m.compute()
    found, = alerts(m)
    assert not found["acknowledged"] and "was published" in found["message"]
    assert m.sql("SELECT price_per_million FROM rate_card WHERE deployment_id = %s ORDER BY 1", (m.dep,)) == price
    m.publish()                                                                   # new prices: the warning is settled
    assert [a["acknowledged"] for a in alerts(m)] == [True]


def test_small_changes_and_prices_set_by_hand_raise_no_alert(m):
    m.aggregate(100_000, 2, start=m.t)
    m.compute()
    m.publish()
    m.sql("UPDATE rate_card SET price_per_million = 1 WHERE deployment_id = %s", (m.dep,))
    m.aggregate(100_500, 2, start=m.t)
    m.compute()
    assert alerts(m) == []


def test_a_rate_card_is_checked_once_per_hour(m):
    from ctm.engine import costing
    m.aggregate(100_000, 2, start=m.t)
    m.compute()
    m.publish()
    now = dt.datetime.now(dt.timezone.utc)
    with m.db.tx(actor="worker") as cur:
        assert costing.check_rate_cards(cur, now)["checked"] >= 1
        assert costing.check_rate_cards(cur, now + dt.timedelta(minutes=59))["checked"] == 0
        assert costing.check_rate_cards(cur, now + dt.timedelta(minutes=61))["checked"] >= 1


# ------------------------------------------------------------------ X07, E06: the parts that were missing
def test_x07_policy_waits_for_a_running_finalization(m, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from ctm.engine import billing
    m.aggregate(100, 2, start=m.t)
    draft = m.invoice()["invoice_id"]
    settle, sent = billing._settle, []
    with ThreadPoolExecutor(1) as pool:
        def meanwhile(*args):
            settle(*args)
            sent.append(pool.submit(m.policy, "event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR))
            with pytest.raises(TimeoutError):
                sent[0].result(timeout=0.5)
        monkeypatch.setattr(billing, "_settle", meanwhile)
        with m.db.tx(actor="test") as cur:
            billing.finalize(cur, draft)
        sent[0].result(timeout=20)
    final = m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,))
    assert final[0]["status"] == "final" and float(final[0]["total"]) == money(0.10)
    m.compute()
    assert m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,)) == final
    assert len(m.sql("SELECT 1 FROM alert WHERE kind = 'late_usage' AND entity = %s", (draft,))) == 1


@pytest.mark.parametrize("before", [True, False])
def test_x07_policy_before_and_after_the_final_commit(m, before):
    from ctm.engine import billing
    m.aggregate(100, 2, start=m.t)
    draft = m.invoice()["invoice_id"]
    if before:                                                                    # no confirmation yet: the hour is undecided
        m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
        with pytest.raises(Exception, match="not billable yet"), m.db.tx(actor="test") as cur:
            billing.finalize(cur, draft)
        return
    with m.db.tx(actor="test") as cur:
        billing.finalize(cur, draft)
    final = m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,))
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    m.compute()
    assert m.sql("SELECT status, total FROM invoice WHERE invoice_id = %s", (draft,)) == final
    assert len(m.sql("SELECT 1 FROM alert WHERE kind = 'late_usage' AND entity = %s", (draft,))) == 1


@pytest.mark.parametrize("scope", ["route_tier", "app_id", "deployment_id"])
def test_e06_event_reported_for_another_scope_is_held(m, scope):
    """The same event in two places cannot count twice, whichever part of the scope differs."""
    m.policy("event_identity", ["request_rollup"], start=m.t, end=m.t + HOUR)
    m.identified([m.event("b", 15, start=m.t)], start=m.t)
    other = {"route_tier": "T3", "app_id": f"a2-{m.id}", "deployment_id": f"d2-{m.id}"}[scope]
    place = {scope: other}
    if scope == "app_id":
        m.sql("INSERT INTO app (app_id, tenant_id, name) VALUES (%s, %s, 'x')", (other, m.tenant))
        place |= {"api_key_id": None, "tenant_id": m.tenant}
    if scope == "deployment_id":
        m.sql("INSERT INTO deployment SELECT (jsonb_populate_record(d, jsonb_build_object('deployment_id', %s::text))).* "
              "FROM deployment d WHERE deployment_id = %s", (other, m.dep))
    m.requests([{"id": "b", "output": 50}], **place)
    m.complete("gateway", 50, 1, start=m.t)
    m.complete("request_rollup", 0, 0, start=m.t)
    m.held("")
