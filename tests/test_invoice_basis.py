"""F-04: a draft becomes final only while its usage, prices, energy and contract are unchanged.

Every case runs through the application and through direct SQL. The world has one metered hour,
100 output tokens for USD 0.10 and 12 facility kWh.
"""
import datetime as dt

import psycopg
import pytest
from test_invoice_integrity import FINAL, race
from test_usage_acceptance import Metered
from test_usage_basis import HOUR

from ctm.engine import billing

STALE = "create the draft again"


class Drafts(Metered):
    """A metered world with one draft, under the three-part tariff by default."""

    def __init__(self, tariff="three_part"):
        super().__init__()
        self.aggregate(100, 2, start=self.t)
        if tariff == "three_part":
            self.contract()
        self.draft = self.invoice()["invoice_id"]

    def change(self, sql):
        names = {k: getattr(self, k) for k in ("tenant", "app", "key", "dep", "id", "t", "day")}
        return self.sql(sql, names | {"end": self.t + HOUR})

    def finalize(self):
        with self.db.tx(actor="test") as cur:
            billing.finalize(cur, self.draft)

    def refused(self):
        with pytest.raises(billing.BillingError, match=STALE):
            self.finalize()
        with pytest.raises(psycopg.Error, match=STALE) as e:
            self.sql(FINAL, (self.draft,), role="finance")
        assert e.value.sqlstate == "CTM03"
        assert self.sql("SELECT status FROM invoice WHERE invoice_id = %s", (self.draft,)) == [{"status": "draft"}]


PARAMETER = "INSERT INTO parameter (key, scope, valid_from, value) VALUES ('{}', {}, %(t)s, {})"
SITE, RACK = "'site:s-' || %(id)s", "'rack:r-' || %(id)s"
CHANGES = {
    "price": "UPDATE rate_card SET price_per_million = 2000 WHERE deployment_id = %(dep)s",
    "price, same amount": "UPDATE rate_card SET price_per_million = 1000.001 WHERE deployment_id = %(dep)s",
    "new price for the first day": """INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                                      VALUES ('standard', %(dep)s, 'output', 1100, %(day)s)""",
    "capacity": "UPDATE tenant_contract SET reserved_gpus = 2 WHERE tenant_id = %(tenant)s",
    "tariff": "UPDATE tenant_contract SET tariff = 'token' WHERE tenant_id = %(tenant)s",
    "base price": "UPDATE tenant_contract SET base_energy_price_per_kwh = 0.2 WHERE tenant_id = %(tenant)s",
    "new contract": "INSERT INTO tenant_contract (tenant_id, valid_from) VALUES (%(tenant)s, %(day)s)",
    "currency": "UPDATE tenant SET currency = 'EUR' WHERE tenant_id = %(tenant)s",
    "weights": "INSERT INTO token_weight (deployment_id, valid_from, w_output) VALUES (%(dep)s, '2026-01-01', 2)",
    "power price": """INSERT INTO power_price (site_id, ts_start, ts_end, energy_per_kwh, grid_per_kwh, tax_per_kwh)
                      VALUES ('s-' || %(id)s, %(t)s, %(end)s, 0.3, 0, 0)""",
    "price parameter": PARAMETER.format("price.energy_per_kwh", SITE, 0.5),
    "emission factor": PARAMETER.format("emission.kg_co2_per_kwh", SITE, 0.5),
    "PUE parameter": PARAMETER.format("facility.pue", RACK, 1.4),
    "corrected reading": "UPDATE meter_reading SET energy_kwh = 11 WHERE meter_id = 'rack-' || %(id)s",
    "removed reading": "DELETE FROM meter_reading WHERE meter_id = 'rack-' || %(id)s",
    "placement": "UPDATE gpu_assignment SET ts_end = %(t)s WHERE deployment_id = %(dep)s",
}


# ------------------------------------------------------------------ every input counts
@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_changed_input_makes_the_draft_stale(database, change):                   # HA-07.1t-y, z1-z5
    d = Drafts()
    assert d.change(change) == 1
    d.refused()
    d.draft = d.invoice()["invoice_id"]
    d.finalize()


def test_changed_usage_makes_the_draft_stale(database):
    d = Drafts("token")
    d.aggregate(0, 1, start=d.t)                                                  # one more request, the same amount
    d.compute()
    d.refused()


def test_usage_of_a_neighbour_changes_the_energy_share(database):
    d = Drafts()
    d.neighbour(300)
    d.compute()
    d.refused()
    lines = {x["line_type"]: x for x in d.invoice()["lines"]}
    assert lines["energy_adjustment"]["info_kwh"] == pytest.approx(3)             # 100 of 400 tokens


def test_edited_draft_is_stale_even_if_its_total_fits(database):
    d = Drafts("token")
    d.sql("UPDATE invoice_line SET amount = 0.05 WHERE invoice_id = %s", (d.draft,))
    d.sql("UPDATE invoice SET total = 0.05 WHERE invoice_id = %s", (d.draft,))
    d.refused()


@pytest.mark.parametrize("header", ["currency = 'EUR'", "period_end = period_end + 1", "basis_digest = NULL"])
def test_edited_header_is_stale(database, header):
    d = Drafts("token")
    d.sql(f"UPDATE invoice SET {header} WHERE invoice_id = %s", (d.draft,))
    d.refused()


# ------------------------------------------------------------------ and nothing else
@pytest.mark.parametrize("tariff,change", [
    ("three_part", """INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                      VALUES ('standard', %(dep)s, 'output', 2000, %(day)s::date + 1)"""),                        # the next price
    ("three_part", """INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                      VALUES ('x' || %(id)s, %(dep)s, 'output', 2000, %(day)s)"""),                               # another list
    ("three_part", "INSERT INTO tenant_contract (tenant_id, valid_from) VALUES (%(tenant)s, %(day)s::date + 1)"),
    ("three_part", "INSERT INTO parameter (key, scope, valid_from, value) VALUES ('price.energy_per_kwh', 'site:x-' || %(id)s, %(t)s, 9)"),
    ("three_part", "INSERT INTO parameter (key, scope, valid_from, value) VALUES ('billing.margin', 'site:s-' || %(id)s, %(t)s, 9)"),
    ("token", CHANGES["power price"]), ("token", CHANGES["price parameter"])])
def test_unrelated_change_does_not_stop_the_draft(database, tariff, change):
    d = Drafts(tariff)
    assert d.change(change) == 1
    d.finalize()


@pytest.mark.parametrize("zone", ["UTC", "Asia/Kolkata"])
def test_recomputing_and_other_session_settings_keep_the_fingerprint(database, zone):
    d = Drafts()
    d.compute()
    d.sql(f"SET LOCAL timezone = '{zone}'; SET LOCAL datestyle = 'German'; {FINAL.replace('%s', repr(d.draft))}")
    assert d.sql("SELECT status FROM invoice WHERE invoice_id = %s", (d.draft,)) == [{"status": "final"}]


def test_energy_stays_if_raw_readings_were_removed(database):
    d = Drafts()
    d.change("DELETE FROM meter_reading WHERE ts_start < %(end)s")
    inv = d.invoice()
    assert {x["line_type"]: x for x in inv["lines"]}["energy_adjustment"]["info_kwh"] == pytest.approx(12)


# ------------------------------------------------------------------ concurrent sessions
@pytest.mark.parametrize("name", ["price", "capacity", "power price", "price parameter", "weights", "placement"])
def test_input_change_and_finalization_exclude_each_other(database, name):        # HA-07.1z1, both orders
    d = Drafts()
    query = CHANGES[name].replace("%(id)s", f"'{d.id}'").replace("%(dep)s", f"'{d.dep}'").replace("%(tenant)s", f"'{d.tenant}'")
    query = query.replace("%(t)s", f"'{d.t}'").replace("%(end)s", f"'{d.t + HOUR}'")
    r = race(d, (query,), (FINAL, (d.draft,)))
    assert r["waited"] and r["error"].sqlstate == "CTM03"
    d.draft = d.invoice()["invoice_id"]
    r = race(d, (FINAL, (d.draft,)), ("UPDATE rate_card SET price_per_million = 3000 WHERE deployment_id = %s", (d.dep,)))
    assert r == {"waited": True}                                                  # the later price does not touch the final invoice


def test_draft_from_mixed_inputs_is_never_final(database, monkeypatch):
    d = Drafts("token")
    lines = billing._lines

    def meanwhile(*args):
        args[0].execute("UPDATE rate_card SET price_per_million = 2000 WHERE deployment_id = %s", (d.dep,))   # after the fingerprint
        return lines(*args)
    monkeypatch.setattr(billing, "_lines", meanwhile)
    d.draft = d.invoice()["invoice_id"]
    d.refused()


# ------------------------------------------------------------------ upgrade
def test_draft_without_fingerprint_must_be_created_again(database):
    d = Drafts("token")
    d.sql("UPDATE invoice SET basis_digest = NULL WHERE invoice_id = %s", (d.draft,))
    d.refused()
    d.draft = d.invoice()["invoice_id"]
    d.finalize()
    with pytest.raises(psycopg.Error, match="is final and cannot be changed"):
        d.sql("UPDATE invoice SET basis_digest = NULL WHERE invoice_id = %s", (d.draft,))


def test_period_is_in_utc(database):
    d = Drafts("token")
    a = d.sql("SELECT ctm_invoice_basis(%s, %s, %s) AS x", (d.tenant, d.day, d.day + dt.timedelta(days=1)))
    b = d.sql("SELECT ctm_invoice_basis(%s, %s, %s) AS x", (d.tenant, d.day, d.day + dt.timedelta(days=2)))
    assert a[0]["x"].startswith("v2:") and a != b
