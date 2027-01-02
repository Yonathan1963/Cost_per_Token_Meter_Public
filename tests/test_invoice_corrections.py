"""F-09: periods of final invoices overlap only if one corrects the other."""
import datetime as dt

import psycopg
import pytest
from test_invoice_basis import Drafts
from test_invoice_integrity import FINAL, Books, race
from test_usage_basis import money

from ctm.engine import billing

DAY = dt.timedelta(days=1)


class Finals(Drafts):
    """One final invoice over USD 0.10 for 100 tokens."""

    def __init__(self, tariff="token"):
        super().__init__(tariff)
        self.finalize()
        self.first = self.draft

    def correct(self, invoice_id=None):
        with self.db.tx(actor="test") as cur:
            inv = billing.correct(cur, invoice_id or self.first)
        self.draft = inv["invoice_id"]
        return inv

    def period(self, start, end):
        with self.db.tx(actor="test") as cur:
            return billing.generate(cur, self.tenant, start, end)

    def charged(self):
        return self.sql("SELECT sum(total) AS s FROM invoice WHERE tenant_id = %s AND status = 'final'", (self.tenant,))[0]["s"]


@pytest.fixture
def f(database):
    return Finals()


# ------------------------------------------------------------------ no second charge
@pytest.mark.parametrize("before,after", [(0, 1), (1, 1), (0, 2), (1, 2)], ids=["same", "earlier", "later", "around"])
def test_overlapping_invoice_is_refused(f, before, after):
    with pytest.raises(billing.BillingError, match=f"{f.first} .* is already final; periods must not overlap"):
        f.period(f.day - before * DAY, f.day + after * DAY)


def test_adjacent_periods_and_other_tenants_are_fine(f):
    assert f.period(f.day - DAY, f.day)["total"] == 0
    assert f.period(f.day + DAY, f.day + 2 * DAY)["total"] == 0
    other = f.neighbour(100)
    with f.db.tx(actor="test") as cur:
        billing.finalize(cur, billing.generate(cur, other, f.day, f.day + DAY)["invoice_id"])


def test_two_overlapping_drafts_only_one_becomes_final(database):
    d = Drafts("token")
    with d.db.tx(actor="test") as cur:
        wide = billing.generate(cur, d.tenant, d.day - DAY, d.day + DAY)["invoice_id"]
    r = race(d, (FINAL, (d.draft,)), (FINAL, (wide,)))                            # two sessions, direct SQL
    assert r["waited"] and r["error"].sqlstate == "CTM04"
    with pytest.raises(billing.BillingError, match="only a correction may do that"), d.db.tx(actor="test") as cur:
        billing.finalize(cur, wide)


# ------------------------------------------------------------------ corrections
def test_correction_charges_the_difference(f):
    f.aggregate(150, 3, start=f.t)                                                # late usage, 150 instead of 100
    f.compute()
    inv = f.correct()
    assert (inv["invoice_id"], inv["corrects"]) == (f"{f.first}-C1", f.first)
    assert [(x["line_type"], x["quantity"], float(x["amount"])) for x in inv["lines"]] == [("credit", -100, -0.10), ("usage", 150, 0.15)]
    assert inv["total"] == money(0.05)
    f.finalize()
    assert float(f.charged()) == money(0.15)                                      # both together: every token once


@pytest.mark.parametrize("tariff", ["token", "three_part"])
def test_chain_of_corrections_ends_at_the_last_result(database, tariff):
    f = Finals(tariff)
    last = f.first
    for n, price in enumerate((2000, 500, 700), start=1):
        f.sql("UPDATE rate_card SET price_per_million = %s WHERE deployment_id = %s", (price, f.dep))
        inv = f.correct(last)
        assert inv["invoice_id"] == f"{f.first}-C{n}" and inv["corrects"] == last
        f.finalize()
        new = sum(float(x["amount"]) for x in inv["lines"] if x["line_type"] != "credit")
        assert float(f.charged()) == money(round(new, 2))
        last = inv["invoice_id"]
    kwh = f.sql("SELECT sum(info_kwh) AS k FROM invoice_line JOIN invoice USING (invoice_id) WHERE tenant_id = %s "
                "AND deployment_id IS NOT NULL", (f.tenant,))[0]["k"]
    assert float(kwh) == pytest.approx(12)                                        # the energy of the hour counts once, too


def test_correction_can_credit_everything(f):
    f.sql("DELETE FROM usage_interval WHERE tenant_id = %s", (f.tenant,))
    f.compute()
    assert f.correct()["total"] == money(-0.10)
    f.finalize()
    assert f.charged() == 0


def test_only_the_latest_final_invoice_can_be_corrected(f):
    draft = f.correct()["invoice_id"]
    assert f.correct()["invoice_id"] == draft                                     # created again, not twice
    with pytest.raises(billing.BillingError, match="is not final"):
        f.correct(draft)
    f.finalize()
    with pytest.raises(billing.BillingError, match=f"already has the correction {draft}"):
        f.correct(f.first)
    with pytest.raises(billing.BillingError, match="periods must not overlap"):
        f.period(f.day, f.day + DAY)
    with pytest.raises(billing.BillingError, match="invoice not found"):
        f.correct("nope")


def test_correction_goes_stale_like_every_draft(f):                               # F-04
    f.correct()
    f.sql("UPDATE rate_card SET price_per_million = 2000 WHERE deployment_id = %s", (f.dep,))
    f.refused()


def test_currency_must_stay(f):
    f.sql("UPDATE tenant SET currency = 'EUR' WHERE tenant_id = %s", (f.tenant,))
    with pytest.raises(billing.BillingError, match="is in USD, but the tenant now uses EUR"):
        f.correct()


def test_late_usage_alert_ends_with_the_correction(f):
    f.aggregate(150, 3, start=f.t)
    f.compute()
    alerts = "SELECT 1 FROM alert WHERE kind = 'late_usage' AND entity = %s"
    assert len(f.sql(alerts, (f.first,))) == 1
    f.correct()
    f.finalize()
    f.sql("DELETE FROM alert WHERE kind = 'late_usage'")
    f.compute()
    assert f.sql(alerts, (f.first,)) == f.sql(alerts, (f.draft,)) == []


def test_api(f):
    r = f.call("POST", f"/invoices/{f.first}/correction", "finance")
    f.call("POST", f"/invoices/{f.first}/correction", "auditor", 403)
    assert f.call("GET", f"/invoices/{f.first}", "auditor")["corrected_by"] is None   # a draft does not count
    f.call("POST", f"/invoices/{r['invoice_id']}/finalize", "finance")
    assert f.call("GET", f"/invoices/{f.first}", "auditor")["corrected_by"] == r["invoice_id"]
    f.call("POST", f"/invoices/{f.first}/correction", "finance", 422)
    csv = f.client.get(f"/api/v1/invoices/{r['invoice_id']}/export.csv", headers={"Authorization": f"Bearer finance-{f.id}"}).text
    assert csv.splitlines()[0].endswith(";corrects") and csv.splitlines()[1].endswith(f";{f.first}")


# ------------------------------------------------------------------ direct SQL
RATED = "UPDATE invoice SET basis_digest = ctm_invoice_basis(tenant_id, period_start, period_end) WHERE invoice_id = %s"


@pytest.mark.parametrize("edit,problem", [
    ("UPDATE invoice SET corrects = NULL WHERE invoice_id = %s", "only a correction may do that"),
    ("UPDATE invoice SET period_end = period_end + 1 WHERE invoice_id = %s", "tenant, period and currency must be those of"),
    ("UPDATE invoice SET currency = 'EUR' WHERE invoice_id = %s", "tenant, period and currency must be those of"),
    ("UPDATE invoice_line SET quantity = -1 WHERE line_type = 'credit' AND invoice_id = %s", "credit lines do not match"),
    ("""WITH x AS (DELETE FROM invoice_line WHERE line_type = 'credit' AND invoice_id = %s RETURNING invoice_id)
        UPDATE invoice i SET total = 0.1 FROM x WHERE i.invoice_id = x.invoice_id""", "credit lines do not match")])
def test_reference_cannot_be_misused(f, edit, problem):
    f.correct()
    f.sql(edit, (f.draft,))
    f.sql(RATED, (f.draft,))                                                      # even with a matching fingerprint
    with pytest.raises(psycopg.Error, match=problem) as e:
        f.sql(FINAL, (f.draft,))
    assert e.value.sqlstate == "CTM04"


def test_reference_to_other_invoices(database):
    b = Books()
    final, draft = b.final("a"), b.draft("b")
    c = b.draft("c")
    for target, problem in ((draft, "is not final"), (c, "is not final")):
        b.sql("UPDATE invoice SET corrects = %s WHERE invoice_id = %s", (target, c))
        b.sql(RATED, (c,))
        with pytest.raises(psycopg.Error, match=problem):
            b.sql(FINAL, (c,))
    other = Books().final("x")
    b.sql("UPDATE invoice SET corrects = %s WHERE invoice_id = %s", (other, c))
    b.sql(RATED, (c,))
    with pytest.raises(psycopg.Error, match="tenant, period and currency"):
        b.sql(FINAL, (c,))
    assert b.state(final)[0][0]["status"] == "final"


def test_two_corrections_of_one_invoice_race(f):
    one = f.correct()["invoice_id"]
    f.sql("""INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, total, corrects)
             SELECT 'copy-' || invoice_id, tenant_id, period_start, period_end, 'draft', total, corrects FROM invoice
             WHERE invoice_id = %s""", (one,))
    f.sql("""INSERT INTO invoice_line (invoice_id, line_no, line_type, deployment_id, token_class, quantity, unit_price_per_million, amount)
             SELECT 'copy-' || invoice_id, line_no, line_type, deployment_id, token_class, quantity, unit_price_per_million, amount
             FROM invoice_line WHERE invoice_id = %s""", (one,))
    f.sql(RATED, (f"copy-{one}",))
    r = race(f, (FINAL, (one,)), (FINAL, (f"copy-{one}",)))
    assert r["waited"] and "already has a correction" in str(r["error"])
