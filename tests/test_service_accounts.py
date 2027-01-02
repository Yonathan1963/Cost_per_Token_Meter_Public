"""F-10: API, worker and collector use database accounts that do not own the tables.

conftest runs these three services with their own accounts in all tests, so a missing right fails the test that needs it.
"""
import datetime as dt
import os
import pathlib

import psycopg
import pytest
import yaml
from psycopg.conninfo import make_conninfo
from test_usage_basis import HOUR, T10, World, money

from ctm import accounts

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVICES = ("api", "worker", "collector")
OFF = "ALTER TABLE {0} DISABLE TRIGGER USER"


def url(service):
    return make_conninfo(os.environ["CTM_DATABASE_URL"], user=accounts.name(service), password=accounts.name(service))


@pytest.fixture
def w(database):
    try:
        for s in SERVICES:
            psycopg.connect(url(s)).close()
    except psycopg.OperationalError:
        pytest.skip("the accounts ctm_api, ctm_worker and ctm_collector do not exist")
    return World()


def attempt(service, *statements):
    """Run them as this service with the context 'system', and undo everything."""
    with psycopg.connect(url(service)) as c:
        try:
            c.execute("SELECT set_config('ctm.role', 'system', true), set_config('ctm.actor', 'x', true)")
            for s in statements:
                c.execute(s)
        finally:
            c.rollback()


@pytest.mark.parametrize("service", SERVICES)
@pytest.mark.parametrize("statement", [
    OFF.format("invoice"), OFF.format("invoice_line"), OFF.format("invoice_evidence"), OFF.format("audit_log"),
    "ALTER TABLE invoice NO FORCE ROW LEVEL SECURITY", "DROP POLICY tenant_isolation ON invoice", "DROP TABLE alert",
    "CREATE TABLE x (y int)", "CREATE OR REPLACE FUNCTION ctm_is_global() RETURNS boolean LANGUAGE sql AS 'SELECT true'",
    "SET session_replication_role = replica", "SET ROLE ctm", "TRUNCATE audit_log",
    "UPDATE audit_log SET actor = 'y'", "DELETE FROM audit_log", "DELETE FROM invoice_evidence",
    "UPDATE schema_migrations SET checksum = 'y'", "INSERT INTO usage_producer_grant DEFAULT VALUES"])
def test_no_service_can_switch_off_a_rule(w, service, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        attempt(service, statement)


def test_accounts_can_connect_where_only_the_owner_may(w):
    """CloudNativePG revokes the rights of PUBLIC on the database. The pods then could not connect at all."""
    names = ", ".join(accounts.name(s) for s in SERVICES)
    with w.db.connect_raw() as owner:
        db = f'DATABASE "{owner.info.dbname}"'
        owner.execute(f"REVOKE ALL ON {db} FROM PUBLIC, {names}")
        try:
            for s in SERVICES:
                with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
                    psycopg.connect(url(s))
            accounts.apply(owner)
            for s in SERVICES:
                psycopg.connect(url(s)).close()
        finally:
            owner.execute(f"GRANT CONNECT, TEMPORARY ON {db} TO PUBLIC")


@pytest.mark.parametrize("service,statement", [
    ("worker", "SELECT token_sha256 FROM principal"),
    ("worker", "UPDATE invoice SET total = 1"),
    ("worker", "INSERT INTO invoice_line SELECT * FROM invoice_line"),
    ("worker", "UPDATE usage_source SET confirmed_at = now()"),
    ("worker", "INSERT INTO usage_source_policy DEFAULT VALUES"),
    ("worker", "UPDATE rate_card SET price_per_million = 0"),
    ("worker", "DELETE FROM meter_reading"),
    ("worker", "SELECT new_row FROM audit_log"),
    ("collector", "SELECT new_row FROM audit_log"),
    ("collector", "SELECT * FROM principal"),
    ("collector", "SELECT * FROM invoice"),
    ("collector", "SELECT * FROM usage_interval"),
    ("collector", "UPDATE meter_reading SET energy_kwh = 0"),
    ("collector", "UPDATE meter SET rack_id = 'x'"),
    ("collector", "SELECT ctm_basis_rebuild('-infinity', 'infinity')"),
])
def test_worker_and_collector_only_reach_their_own_work(w, service, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        attempt(service, statement)


@pytest.mark.parametrize("statement", [
    "SELECT token_sha256 FROM principal", "SELECT * FROM principal", "UPDATE principal SET role = 'operator'",
    "INSERT INTO billable_usage_interval DEFAULT VALUES", "UPDATE billable_usage_interval SET output_tokens = 1",
    "DELETE FROM billable_usage_interval", "DELETE FROM usage_hold", "DELETE FROM usage_change", "UPDATE usage_change SET hour = now()",
    "UPDATE usage_source SET confirmed_at = now()", "INSERT INTO usage_source_account VALUES ('a', 'b', 'c')",
    "INSERT INTO usage_source_policy DEFAULT VALUES", "UPDATE usage_source_policy SET valid_to = now()",
    "UPDATE usage_request_conflict SET decision = 'keep'", "UPDATE request_usage SET output_tokens = 1",
    "SELECT ctm_basis_rebuild('-infinity', 'infinity')", "SELECT ctm_basis_accept(1, now(), now())",
    "INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, deployment_id, source) VALUES"
    " ('2026-11-03 10:00Z', '2026-11-03 11:00Z', 'x', 'x', 'x', 'request_rollup')"])
def test_api_cannot_write_the_basis_or_read_token_hashes(w, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        attempt("api", statement)


OPERATOR_CALLS = [
    "ctm_principal_create({0}, 'evil', 'x', 'operator', NULL, 'x')", "ctm_principal_disable({0}, 'evil')",
    "ctm_source_confirm({0}, 'x', 'gateway', 'x')", "ctm_source_account({0}, 'x', 'gateway', 'evil', true, 'x')",
    "ctm_policy_add({0}, 1, 'single_source', 'evil', '{{}}', NULL, now(), NULL, 'x')", "ctm_policy_close({0}, 1, now(), 'x')",
    "ctm_request_conflict_decide({0}, 1, 'replace', 'x')"]


@pytest.mark.parametrize("call", OPERATOR_CALLS)
def test_decisions_need_the_credential_of_an_operator(w, call):
    """The database password of the API is not enough, and neither is the token of another role."""
    from ctm.seed import sha
    for credential in ("NULL", "'guess'", f"'{sha(f'finance-{w.id}')}'", f"'{sha(f'ingest-{w.id}')}'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="active account with the role operator"):
            attempt("api", f"SELECT {call.format(credential)}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied"):
        attempt("worker", f"SELECT {call.format('NULL')}")


def test_a_disabled_operator_decides_nothing(w):
    """The API remembers a token for 30 seconds. The database does not."""
    assert set(w.call("GET", "/me", "operator")) == {"principal_id", "name", "role", "tenant_id", "is_global"}  # no credential
    with w.db.tx(actor="test") as cur:
        cur.execute("UPDATE principal SET disabled = true WHERE principal_id = %s", (f"operator-{w.id}",))
    w.policy("single_source", ["request_rollup"], expect=422)


def test_audit_names_the_account_of_the_credential(w):
    from ctm.seed import sha
    with psycopg.connect(url("api")) as c:
        c.execute("SELECT set_config('ctm.role', 'system', true), set_config('ctm.actor', 'somebody else', true)")
        c.execute("SELECT ctm_source_confirm(%s, %s, 'new', 'x')", (sha(f"operator-{w.id}"), w.tenant))
        assert c.execute("SELECT actor FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone() == (f"operator-{w.id}",)
        assert c.execute("SELECT confirmed_by FROM usage_source WHERE source = 'new'").fetchone() == (f"operator-{w.id}",)
        c.rollback()


def test_a_window_without_judgment_or_whole_hours_is_not_billed(w):
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2)
    w.complete("gateway", 100, 2)
    with psycopg.connect(url("api")) as c:
        c.execute("SELECT set_config('ctm.role', 'system', true)")
        c.execute("SELECT ctm_basis_resolve(%s, %s, '{}', '{}', '{}')", (T10, T10 + HOUR))
        assert c.execute("SELECT reason FROM usage_hold WHERE tenant_id = %s", (w.tenant,)).fetchall() == [("NOT_JUDGED",)]
        # the notes were not taken with ctm_basis_begin(), so the hour stays open as well
        assert c.execute("SELECT count(*) FROM usage_change WHERE tenant_id = %s", (w.tenant,)).fetchone()[0] > 0
        c.rollback()
    with pytest.raises(psycopg.Error, match="whole UTC hours"):
        attempt("api", "SELECT ctm_basis_resolve('2026-11-03 10:30Z', '2026-11-03 11:00Z', '{}', '{}', '{}')")
    assert w.invoice()["total"] == money(0.10)


@pytest.mark.parametrize("table", ["usage_hold", "usage_change", "principal", "usage_source", "invoice"])
def test_a_temporary_table_hides_nothing(w, table):
    """A service may create temporary tables. The functions of the database must not use them."""
    with w.db.tx() as cur:
        cur.execute("""SELECT proname FROM pg_proc p JOIN pg_language l ON l.oid = prolang
                       WHERE pronamespace = current_schema()::regnamespace AND proname LIKE 'ctm%%' AND lanname = 'plpgsql'
                         AND NOT coalesce(proconfig::text, '') LIKE '%%pg_temp%%'""")
        assert cur.fetchall() == []
    w.aggregate(100, 2, source="new")
    fake = f"CREATE TEMP TABLE {table} (LIKE {table} INCLUDING DEFAULTS)"
    if table == "principal":                                      # with an operator whose token is known
        fake = """CREATE TEMP TABLE principal AS
                  SELECT 'x' AS principal_id, 'x' AS name, 'operator' AS role, NULL AS tenant_id, 'known' AS token_sha256,
                         false AS disabled"""
    for credential in ("NULL", "'known'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="active account"):
            attempt("api", fake, f"SELECT ctm_source_confirm({credential}, '{w.tenant}', 'new', 'x')")
    with psycopg.connect(url("api")) as c:
        c.execute("SELECT set_config('ctm.role', 'system', true)")
        c.execute(fake)
        c.execute("SELECT ctm_basis_begin(%s, %s)", (T10, T10 + HOUR))
        assert c.execute("SELECT ctm_basis_resolve(%s, %s, '{}', '{}', '{}')", (T10, T10 + HOUR)).fetchone()[0] >= 1
        c.rollback()


def test_api_creates_only_the_first_operator(w):
    """A new installation has no operator yet. Later the same call must not add one."""
    from ctm import seed
    with psycopg.connect(url("api"), row_factory=psycopg.rows.dict_row) as c:
        c.execute("SELECT set_config('ctm.role', 'system', true)")
        with c.cursor() as cur:
            seed.bootstrap(cur, "first")
            assert cur.execute("SELECT * FROM ctm_authenticate(%s)", (seed.sha("first"),)).fetchall() == []
        c.rollback()
    with w.db.tx(actor="test") as cur, cur.connection.transaction(force_rollback=True):
        cur.execute("UPDATE principal SET disabled = true WHERE role = 'operator'")
        cur.execute("DELETE FROM principal WHERE principal_id = 'bootstrap-operator'")
        seed.bootstrap(cur, "first")
        cur.execute("SELECT role FROM ctm_authenticate(%s)", (seed.sha("first"),))
        assert cur.fetchone()["role"] == "operator"


def test_operator_creates_and_disables_an_account(w):
    pid = f"new-{w.id}"
    made = w.client.post("/api/v1/principals", headers={"Authorization": f"Bearer operator-{w.id}"},
                         json={"principal_id": pid, "role": "auditor"})
    head = {"Authorization": f"Bearer {made.json()['token']}"}
    assert w.client.get("/api/v1/me", headers=head).status_code == 200
    assert pid in {p["principal_id"] for p in w.call("GET", "/principals", "operator")}
    w.call("POST", f"/principals/{pid}/disable", "operator")
    with w.db.tx() as cur:
        cur.execute("SELECT actor, action FROM audit_log WHERE entity = 'principal' AND new_row->>'principal_id' = %s ORDER BY audit_id",
                    (pid,))
        assert [(r["actor"], r["action"]) for r in cur.fetchall()] == [(f"operator-{w.id}", "INSERT"), (f"operator-{w.id}", "UPDATE")]


def test_worker_does_its_jobs_with_its_own_account(w):
    """All jobs, with a policy, late usage of a final invoice and changed prices."""
    from ctm.engine import billing
    from ctm.worker import Worker
    now = T10 + HOUR + dt.timedelta(minutes=5)
    w.request("a", 5)
    w.request("b", 15)
    w.identified([w.event("a", 5), w.event("b", 15)])
    w.policy("event_identity", ["request_rollup"])
    w.complete("gateway", 100, 2)
    w.complete("request_rollup", 100, 2)
    w.request("c", 5, start=T10 - 10 * HOUR)
    out = Worker().run_once(now)
    assert set(out) == {"rollup", "allocate", "late", "prices", "quality"}          # a failed job is missing here
    assert sorted(b["output_tokens"] for b in w.basis()) == [50, 100]
    with w.db.tx(actor="test") as cur:
        draft = billing.generate(cur, w.tenant, w.day, w.day + dt.timedelta(days=1))
        billing.finalize(cur, draft["invoice_id"])
        cur.execute("""INSERT INTO rate_card_source (rate_card_id, valid_from, period_start, period_end, prices)
                       VALUES ('standard', '2026-01-01', %s, %s, %s) ON CONFLICT (rate_card_id, valid_from)
                       DO UPDATE SET prices = EXCLUDED.prices, checked_at = NULL, period_start = EXCLUDED.period_start,
                           period_end = EXCLUDED.period_end""", (T10, T10 + HOUR, psycopg.types.json.Jsonb([[w.dep, "output", 1000]])))
    w.request("d", 5, start=T10 - 9 * HOUR)
    assert set(Worker().run_once(now)) == set(out)
    assert set(Worker().run_once(now.replace(hour=0, minute=5))) == set(out)
    with w.db.tx(actor="test") as cur:
        cur.execute("SELECT kind FROM alert WHERE kind = 'late_usage' AND entity = %s OR message LIKE %s",
                    (draft["invoice_id"], f"%{w.dep}/%"))
        assert {r["kind"] for r in cur.fetchall()} == {"late_usage", "stale_rate_card"}
        cur.execute("DELETE FROM rate_card_source WHERE rate_card_id = 'standard' AND valid_from = '2026-01-01'")


def test_collector_takes_over_a_changed_assignment(w):
    from ctm.collector import Collector
    with w.db.tx(actor="test") as cur:
        cur.execute("INSERT INTO site (site_id, name) VALUES (%s, 's')", (w.id,))
        cur.execute("INSERT INTO rack (rack_id, site_id) VALUES (%s, %s)", (w.id, w.id))
        cur.execute("INSERT INTO node (node_id, rack_id) VALUES (%s, %s)", (w.id, w.id))
        cur.execute("INSERT INTO gpu (gpu_uuid, node_id) VALUES (%s, %s)", (w.id, w.id))
        cur.execute("INSERT INTO deployment (deployment_id, model_name, valid_from) VALUES (%s, 'm', '2026-01-01')", (f"{w.dep}-2",))
    from ctm.adapters.base import Sample
    c = psycopg.connect(url("collector"), row_factory=psycopg.rows.dict_row)
    with c, c.cursor() as cur:
        cur.execute("SELECT set_config('ctm.role', 'system', true), set_config('ctm.actor', 'x', true)")
        for i, dep in enumerate((w.dep, f"{w.dep}-2")):
            Collector._assign(cur, w.id, Sample("m", T10 + i * HOUR, labels={"deployment_id": dep}))
    with w.db.tx() as cur:
        cur.execute("SELECT deployment_id, ts_end FROM gpu_assignment WHERE gpu_uuid = %s ORDER BY ts_start", (w.id,))
        assert [(r["deployment_id"], r["ts_end"]) for r in cur.fetchall()] == [(w.dep, T10 + HOUR), (f"{w.dep}-2", None)]


def test_api_reports_its_account(w):
    assert w.call("GET", "/audit/verify", "auditor")["database_account"] is None
    with w.db.tx() as cur:
        assert "owns the tables" in accounts.problem(cur)
    w.aggregate(100, 2)
    assert w.invoice()["total"] == money(0.10)


def test_dashboard_reports_a_quality_alert(w):
    """The dashboard and the quality page check the day and store what they find. Without a finding nothing is written."""
    with w.db.tx(actor="test") as cur:
        cur.execute("INSERT INTO site (site_id, name) VALUES (%s, 's')", (w.id,))
        cur.execute("INSERT INTO pue_reading (site_id, ts_start, pue) VALUES (%s, %s, 5)", (w.id, T10))
    period = f"start={T10:%Y-%m-%d}&end={T10 + 24 * HOUR:%Y-%m-%d}"
    for role in ("operator", "auditor"):
        found = [a for a in w.call("GET", f"/dashboard?{period}", role)["pue"] if a["site_id"] == w.id]
        assert float(found[0]["pue"]) == 5
    w.call("GET", f"/quality?day={T10:%Y-%m-%d}", "operator")
    assert [a["kind"] for a in w.call("GET", "/alerts", "operator") if a["entity"] == w.id] == ["facility_gap"]


def test_every_table_has_a_decision(w):
    """A new table must be entered in accounts.py: for a service, or as unused."""
    with w.db.tx() as cur:
        cur.execute("SELECT relname, relkind::text AS kind FROM pg_class"
                    " WHERE relnamespace = current_schema()::regnamespace AND relkind IN ('r', 'v')")
        found = {r["relname"]: r["kind"] for r in cur.fetchall()}
    listed = {t for rights in accounts.RIGHTS.values() for tables in rights.values() for t in tables}
    listed |= {t for tables in accounts.COLUMNS.values() for t in tables}
    assert listed <= set(found)
    assert {t for t, kind in found.items() if kind == "r"} - listed == accounts.UNUSED


def test_migrate_restores_exactly_the_listed_rights(w):
    from ctm.migrate import migrate
    with w.db.tx(actor="test") as cur:
        cur.execute("GRANT ALL ON invoice, principal TO ctm_collector")
        cur.execute("REVOKE SELECT ON meter FROM ctm_collector")
    attempt("collector", "SELECT * FROM invoice")
    migrate()
    attempt("collector", "SELECT * FROM meter")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        attempt("collector", "SELECT * FROM invoice")


@pytest.mark.parametrize("required", [False, True])
def test_missing_accounts(database, monkeypatch, caplog, required):
    """Installations with one account keep working, unless the deployment asks for separate accounts."""
    import dataclasses

    from ctm import db
    monkeypatch.setattr(accounts, "settings", dataclasses.replace(
        accounts.settings, db_account_prefix="nobody_", db_accounts_required=required))
    with db.connect_raw() as c:
        if required:
            with pytest.raises(RuntimeError, match="nobody_api, nobody_worker, nobody_collector"):
                accounts.apply(c)
        else:
            assert len(accounts.apply(c)) == 3
            assert "can only use the owner account" in caplog.text


def test_services_warn_about_the_owner_account(database, caplog):
    accounts.warn("worker")
    assert "use a separate account for the worker" in caplog.text


# ------------------------------------------------------------------ deployment
def test_compose_gives_the_owner_to_no_running_service():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    users = {n: s["environment"]["CTM_DATABASE_URL"].split("//")[1].split(":")[0]
             for n, s in services.items() if "CTM_DATABASE_URL" in s.get("environment", {})}
    assert users == {"migrate": "ctm", "seed": "ctm", "api": "ctm_api", "worker": "ctm_worker", "collector": "ctm_collector"}
    assert {n for n, s in services.items() if s.get("restart") == "no"} == {"accounts", "migrate", "seed"}
    script = (ROOT / "db" / "accounts" / "create.sh").read_text(encoding="utf-8")
    assert all(f"account {accounts.name(s)} " in script for s in SERVICES)
