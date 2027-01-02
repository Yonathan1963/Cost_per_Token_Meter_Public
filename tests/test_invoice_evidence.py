"""F-06 and F-07: a final invoice keeps the evidence it was computed from, and nobody can replace it."""
import json

import psycopg
import pytest
from test_invoice_basis import CHANGES, Drafts
from test_invoice_corrections import Finals
from test_invoice_integrity import FINAL, Books
from test_usage_basis import HOUR, money

from ctm.engine import billing


def trace(f, role="auditor", live="", invoice=None):
    return f.call("GET", f"/invoices/{invoice or f.first}/trace{live}", role)


def tamper(f, statement, args=()):
    """What only the owner of the tables can do: switch the rules off."""
    with f.db.tx(actor="owner") as cur:
        cur.execute("ALTER TABLE invoice_evidence DISABLE TRIGGER invoice_evidence_guard")
        cur.execute("ALTER TABLE invoice_evidence NO FORCE ROW LEVEL SECURITY")
        cur.execute(statement, args)
        assert cur.rowcount == 1
        cur.execute("ALTER TABLE invoice_evidence FORCE ROW LEVEL SECURITY")
        cur.execute("ALTER TABLE invoice_evidence ENABLE TRIGGER invoice_evidence_guard")


@pytest.fixture
def f(database):
    return Finals("three_part")


# ------------------------------------------------------------------ F-06: the trace of a final invoice
def test_evidence_explains_the_invoice(f):
    t = trace(f)
    assert t["evidence"]["state"] == "frozen" and len(t["evidence"]["digest"]) == 64
    row, = t["usage_rows"]
    assert (row["output_tokens"], row["requests"], row["source"], row["basis"], row["intervals"]) == (100, 2, "gateway", "sole_source", 1)
    assert row["ts_start"] == f.t.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    energy, = t["energy_hours"]
    assert energy["facility_kwh"] == pytest.approx(12) and energy["ts_start"] == row["ts_start"]
    assert {m["level"]: m["energy_kwh"] for m in t["meter_readings"]} == {"rack": 10, "node": 10}
    assert t["inputs"]["price"][0]["price_per_million"] == 1000
    assert t["inputs"]["contract"][0]["base_energy_price_per_kwh"] == 0.1
    assert {"parameter", "placement", "currency"} <= t["inputs"].keys()


@pytest.mark.parametrize("change", [k for k in CHANGES if k != "placement"] + ["usage", "energy"])
def test_later_changes_do_not_reach_the_evidence(f, change):                      # HA-07.1z32, z33
    before = trace(f)
    if change == "usage":
        f.aggregate(150, 3, start=f.t)
    elif change == "energy":
        f.sql("UPDATE deployment_energy SET facility_kwh = 150 WHERE deployment_id = %s", (f.dep,))
    else:
        f.change(CHANGES[change])
    if change != "energy":
        f.compute()
    assert trace(f) == before
    live = trace(f, live="?live=true")
    assert live["evidence"] == {"state": "live"}
    if change == "usage":
        assert live["usage_rows"][0]["output_tokens"] == 150
    if change == "energy":
        assert live["energy_hours"][0]["facility_kwh"] == 150


def test_evidence_outlives_the_raw_data(f):
    before = trace(f)
    f.change("DELETE FROM meter_reading WHERE ts_start < %(end)s")
    f.sql("DELETE FROM usage_interval WHERE tenant_id = %s", (f.tenant,))
    assert trace(f) == before


def test_draft_shows_live_data(database):
    d = Drafts("token")
    assert trace(d, invoice=d.draft)["evidence"] == {"state": "live"}


def test_tenants_see_their_own_evidence_without_site_prices(f):
    t = trace(f, "viewer")
    assert t["evidence"]["state"] == "frozen" and t["usage_rows"] and "inputs" not in t
    other = Finals()
    other.call("GET", f"/invoices/{f.first}/trace", "viewer", 404)
    count = "SELECT count(*) AS n FROM invoice_evidence WHERE invoice_id = %s"
    assert other.sql(count, (f.first,), role="tenant_viewer", tenant_id=other.tenant) == [{"n": 0}]
    assert other.sql(count, (f.first,), role="tenant_viewer", tenant_id=f.tenant) == [{"n": 1}]


def test_correction_has_its_own_evidence(f):
    before = trace(f)
    f.aggregate(150, 3, start=f.t)
    f.compute()
    f.correct()
    f.finalize()
    assert trace(f) == before
    assert trace(f, invoice=f.draft)["usage_rows"][0]["output_tokens"] == 150


# ------------------------------------------------------------------ invoices from before the migration
def test_old_invoice_without_evidence_says_so(f):
    f.sql("DELETE FROM usage_change")
    with f.db.tx(actor="owner") as cur:                                           # as after an upgrade
        cur.execute("ALTER TABLE invoice DISABLE TRIGGER invoice_freeze")
        cur.execute("""INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, total)
                       VALUES (%s, %s, '2020-01-01', '2020-02-01', 'draft', 0)""", (f"old-{f.id}", f.tenant))
        cur.execute("INSERT INTO invoice_line (invoice_id, line_no, amount) VALUES (%s, 1, 0)", (f"old-{f.id}",))
        cur.execute(FINAL, (f"old-{f.id}",))
        cur.execute("ALTER TABLE invoice ENABLE TRIGGER invoice_freeze")
    t = trace(f, invoice=f"old-{f.id}")
    assert t["evidence"]["state"] == "unavailable" and t["usage_rows"] == t["energy_hours"] == t["meter_readings"] == []
    assert trace(f, invoice=f"old-{f.id}", live="?live=true")["evidence"]["state"] == "live"
    assert f"old-{f.id}" in f.call("GET", "/audit/verify", "auditor")["invoice_evidence"]["unavailable"]


# ------------------------------------------------------------------ F-07: nobody can hand evidence in
@pytest.mark.parametrize("role", ["system", "operator", "finance", "auditor", "tenant_admin"])
def test_evidence_cannot_be_written(f, role):                                     # HA-07.1z36
    d = Drafts("token")
    tenant = f.tenant if role == "tenant_admin" else None
    for statement, args in [
            ("INSERT INTO invoice_evidence (invoice_id, content, digest) VALUES (%s, '{}', ctm_sha256('{}'))", (d.draft,)),
            ("UPDATE invoice_evidence SET content = '{}', digest = ctm_sha256('{}') WHERE invoice_id = %s", (f.first,)),
            ("UPDATE invoice_evidence SET created_at = now() WHERE invoice_id = %s", (f.first,)),
            ("DELETE FROM invoice_evidence WHERE invoice_id = %s", (f.first,)), ("TRUNCATE invoice_evidence", ())]:
        with pytest.raises(psycopg.Error, match="written once") as e:
            f.sql(statement, args, role=role, tenant_id=tenant)
        assert e.value.sqlstate == "CTM05"
    assert trace(f)["evidence"]["state"] == "frozen"


CONTENT = "UPDATE invoice_evidence SET content = {0}, digest = ctm_sha256(({0})::text) WHERE invoice_id = %s"
ROWS = "content #> '{inputs,usage}'"


@pytest.mark.parametrize("statement,problem", [                                   # HA-07.1z36, z39
    ("UPDATE invoice_evidence SET content = jsonb_set(content, '{inputs,usage,0,output_tokens}', '1') WHERE invoice_id = %s",
     "does not match its digest"),
    ("UPDATE invoice_evidence SET digest = ctm_sha256('x') WHERE invoice_id = %s", "does not match its digest"),
    (CONTENT.format("jsonb_set(content, '{inputs,usage,0,output_tokens}', '1')"), "audit log does not confirm"),
    (CONTENT.format("jsonb_set(content, '{inputs,usage}', '[]')"), "audit log does not confirm"),
    (CONTENT.format(f"jsonb_set(content, '{{inputs,usage}}', ({ROWS}) || ({ROWS}))"), "audit log does not confirm"),
    (CONTENT.format("content #- '{inputs,energy}'"), "audit log does not confirm"),
    (CONTENT.format("jsonb_set(content, '{lines,0,amount}', '99')"), "the lines differ"),
    (CONTENT.format("content #- '{lines,0}'"), "the lines differ"),
    (CONTENT.format("jsonb_set(content, '{invoice,total}', '1')"), "the invoice differs"),
    (CONTENT.format("'{}'::jsonb"), "unknown format"), (CONTENT.format("'[]'::jsonb"), "unknown format"),
    ("DELETE FROM invoice_evidence WHERE invoice_id = %s", "was removed")])
def test_manipulated_evidence_is_not_shown(f, statement, problem):
    tamper(f, statement, (f.first,))
    t = trace(f)
    assert t["evidence"]["state"] == "damaged" and problem in t["evidence"]["reason"]
    assert t["usage_rows"] == t["energy_hours"] == t["meter_readings"] == [] and "inputs" not in t
    assert problem in f.call("GET", "/audit/verify", "auditor")["invoice_evidence"]["damaged"][f.first]


def test_evidence_of_another_invoice_is_not_accepted(f):
    other = Finals("three_part")
    tamper(f, """UPDATE invoice_evidence e SET content = o.content, digest = o.digest FROM invoice_evidence o
                 WHERE o.invoice_id = %s AND e.invoice_id = %s""", (other.first, f.first))
    assert "the invoice differs" in trace(f)["evidence"]["reason"]


def test_wrong_quantities_are_refused_even_with_a_matching_fingerprint(database):  # the limit left by F-04
    d = Drafts("token")
    d.sql("UPDATE invoice_line SET quantity = 50 WHERE invoice_id = %s", (d.draft,))
    d.sql("UPDATE invoice SET basis_digest = ctm_invoice_basis(tenant_id, period_start, period_end) WHERE invoice_id = %s", (d.draft,))
    with pytest.raises(psycopg.Error, match="are not those of the usage"):
        d.sql(FINAL, (d.draft,))
    assert d.sql("SELECT 1 FROM invoice_evidence WHERE invoice_id = %s", (d.draft,)) == []


def test_rollback_leaves_neither_final_invoice_nor_evidence(database):
    d = Drafts("token")
    with pytest.raises(RuntimeError), d.db.tx(actor="test") as cur:
        billing.finalize(cur, d.draft)
        raise RuntimeError
    assert d.sql("SELECT i.status, e.invoice_id FROM invoice i LEFT JOIN invoice_evidence e USING (invoice_id) WHERE i.invoice_id = %s",
                 (d.draft,)) == [{"status": "draft", "invoice_id": None}]
    d.finalize()
    first = trace(d, invoice=d.draft)
    assert first["evidence"]["state"] == "frozen"
    d.call("POST", f"/invoices/{d.draft}/finalize", "finance", 422)               # HA-07.1z60: a repeated request changes nothing
    assert trace(d, invoice=d.draft) == first


# ------------------------------------------------------------------ reconciliation
def test_every_final_invoice_has_exactly_one_evidence(database):                  # HA-07.1z61
    b, f = Books(), Finals()
    b.final("a")
    b.final("b")
    ids = {r["invoice_id"] for r in b.sql("SELECT invoice_id FROM invoice WHERE status = 'final'")}
    check = f.call("GET", "/audit/verify", "auditor")
    assert check["valid"] and check["invoice_evidence"]["final"] == len(ids)
    evidence = b.sql("SELECT invoice_id FROM invoice_evidence")
    logged = b.sql("SELECT 1 FROM audit_log WHERE entity = 'invoice_evidence' AND new_row ->> 'invoice_id' LIKE %s",
                   (f"%{b.id}",))
    assert len(evidence) == len({r["invoice_id"] for r in evidence}) and len(logged) == 2
    assert {f.first, f"a-{b.id}", f"b-{b.id}"} <= {r["invoice_id"] for r in evidence} <= ids


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "America/New_York"])
def test_evidence_holds_in_every_session(f, zone):
    row, = f.sql(f"SELECT set_config('timezone', '{zone}', true), ctm_invoice_evidence_problem(%s) AS p", (f.first,))
    assert row["p"] is None


def test_evidence_groups_minutes_per_hour(database):
    d = Drafts("token")
    for i in range(3):
        d.aggregate(10, 1, start=d.t + HOUR + i * HOUR / 60, end=d.t + HOUR + (i + 1) * HOUR / 60)
    d.draft = d.invoice()["invoice_id"]
    d.finalize()
    rows = trace(d, invoice=d.draft)["usage_rows"]
    assert [(r["output_tokens"], r["intervals"]) for r in rows] == [(100, 1), (30, 3)]
    assert float(json.loads(json.dumps(trace(d, invoice=d.draft)["invoice"]["total"]))) == money(0.13)
