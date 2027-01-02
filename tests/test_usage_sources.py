"""F-01, S06 and limit 5: a new source counts after its confirmation, and only its own accounts may send for it."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from test_usage_basis import HOUR, T10, World, money


class New(World):
    """A tenant whose sources nobody has confirmed yet, and a second ingest account."""

    def __init__(self):
        super().__init__()
        from ctm import seed
        with self.db.tx(actor="test") as cur:
            seed.ensure_principal(cur, f"second-{self.id}", "second", "ingest", None, f"second-{self.id}")

    def confirm(self, cur, tenant, sources=()):
        pass

    def decide(self, action, source="gateway", role="operator", expect=200, **extra):
        return self.call("POST", "/usage/sources", role, expect, **{"tenant_id": self.tenant, "source": source, "action": action,
                                                                    "reason": "test", **extra})

    def sources(self):
        return {s["source"]: s for s in self.call("GET", "/usage/sources", "auditor") if s["tenant_id"] == self.tenant}

    def send(self, role, output=100, expect=200, **extra):
        return self.call("POST", "/ingest/usage", role, expect, records=[{
            "ts_start": T10.isoformat(), "ts_end": (T10 + HOUR).isoformat(), "output": output, "requests": 2, **self.scope(), **extra}])


@pytest.fixture
def n(database):
    return New()


# ------------------------------------------------------------------ confirmation (S06)
def test_new_source_is_held_until_an_operator_confirms_it(n):
    n.aggregate(100, 2)
    n.held("UNCONFIRMED_SOURCE")
    s = n.sources()["gateway"]
    assert s["confirmed_at"] is None and s["accounts"] == [f"ingest-{n.id}"]
    n.decide("confirm")
    assert n.invoice()["total"] == money(0.10)
    s = n.sources()["gateway"]
    assert (s["confirmed_by"], s["reason"]) == (f"operator-{n.id}", "test")


def test_requests_are_a_source_too(n):
    n.call("POST", "/ingest/requests", requests=[{"request_id": f"a-{n.id}", "ts": T10.isoformat(), "output_tokens": 50, **n.scope()}])
    n.held("UNCONFIRMED_SOURCE")
    n.decide("confirm", "request_rollup")
    assert n.invoice()["total"] == money(0.05)


def test_worker_judges_stored_hours_again_after_the_confirmation(n):
    from ctm.engine import allocation
    n.aggregate(100, 2)
    n.held("UNCONFIRMED_SOURCE")
    n.decide("confirm")
    assert n.basis() == []
    with n.db.tx(actor="worker") as cur:
        allocation.catch_up(cur, T10 + 24 * HOUR, actor="worker")
    assert [b["output_tokens"] for b in n.basis()] == [100]


def test_a_new_source_next_to_a_confirmed_one_holds_both(n):
    """Nobody knows yet whether both describe the same work. Confirming is not enough, a policy has to decide."""
    n.decide("confirm")
    n.decide("allow", account=f"ingest-{n.id}")
    n.aggregate(100, 2)
    n.aggregate(100, 2, "other")
    n.held("AMBIGUOUS_SOURCES")
    n.decide("confirm", "other")
    n.held("AMBIGUOUS_SOURCES")


@pytest.mark.parametrize("mode", ["single_source", "event_identity"])
def test_a_policy_does_not_replace_the_confirmation(n, mode):
    n.policy(mode, ["request_rollup"])
    n.identified([n.event("a", 5), n.event("b", 15)])
    n.complete("gateway", 100, 2)
    n.complete("request_rollup", 0, 0)
    n.held("UNCONFIRMED_SOURCE")
    n.decide("confirm")
    if mode == "event_identity":
        n.held("UNCONFIRMED_SOURCE")                                              # it needs both feeds
        n.decide("confirm", "request_rollup")
    assert n.invoice()["total"] == money(0.10)


def test_each_tenant_confirms_its_own_source(n):
    n.aggregate(100, 2)
    n.decide("confirm")
    other = New()
    other.aggregate(100, 2)
    other.held("UNCONFIRMED_SOURCE")


# ------------------------------------------------------------------ accounts (limit 5)
@pytest.mark.parametrize("confirmed", [False, True])
def test_another_account_cannot_send_or_correct(n, confirmed):
    n.send("ingest")
    if confirmed:
        n.decide("confirm")
    assert "may not send" in n.send("second", 999, 403)["detail"]
    n.complete("gateway", 1, 1, expect=422)                                       # own account: only the policy is missing
    n.call("POST", "/ingest/coverage", "second", 403, windows=[{
        "ts_start": T10.isoformat(), "ts_end": (T10 + HOUR).isoformat(), "source": "gateway", "requests": 1, **n.scope()}])
    with n.db.tx(actor="test") as cur:
        cur.execute("SELECT output_tokens FROM usage_interval WHERE tenant_id = %s", (n.tenant,))
        assert [r["output_tokens"] for r in cur.fetchall()] == [100]


def test_operator_allows_and_revokes_an_account(n):
    n.send("ingest")
    n.decide("allow", account=f"second-{n.id}")
    n.send("second")
    n.decide("revoke", account=f"ingest-{n.id}")
    n.send("ingest", expect=403)
    assert n.sources()["gateway"]["accounts"] == [f"second-{n.id}"]


def test_nobody_claims_a_confirmed_source_without_accounts(n):
    n.decide("confirm")
    n.send("ingest", expect=403)
    n.send("operator")                                                            # an operator may send under every name
    n.decide("allow", account=f"ingest-{n.id}")
    n.send("ingest")


def test_one_refused_record_refuses_the_delivery(n):
    n.send("ingest")
    n.call("POST", "/ingest/usage", "second", 403, records=[
        {"ts_start": T10.isoformat(), "ts_end": (T10 + HOUR).isoformat(), "output": 1, "requests": 1, "source": s, **n.scope()}
        for s in ("mine", "gateway")])
    assert set(n.sources()) == {"gateway"}


def test_two_accounts_cannot_claim_one_name(n):
    def send(role):
        return n.client.post("/api/v1/ingest/usage", headers={"Authorization": f"Bearer {role}-{n.id}"}, json={"records": [{
            "ts_start": T10.isoformat(), "ts_end": (T10 + HOUR).isoformat(), "output": 1, "requests": 1, **n.scope()}]}).status_code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, ["ingest", "second"])) == [200, 403]


def test_account_of_another_tenant_cannot_claim(n):
    other = New()
    with n.db.tx(actor="test") as cur:
        cur.execute("UPDATE principal SET tenant_id = %s WHERE principal_id = %s", (other.tenant, f"second-{n.id}"))
    assert "another tenant" in n.send("second", expect=403)["detail"]


def test_only_an_operator_decides(n):
    n.send("ingest")
    for role in ("ingest", "finance", "auditor", "viewer"):
        n.decide("confirm", role=role, expect=403)
    n.call("GET", "/usage/sources", "viewer", 403)
    for wrong in ({"reason": " "}, {"action": "x"}, {"action": "allow"}, {"action": "allow", "account": "nobody"},
                  {"action": "allow", "account": f"finance-{n.id}"}, {"action": "allow", "source": "none", "account": f"ingest-{n.id}"},
                  {"tenant_id": "nobody"}):
        n.decide(**{"action": "confirm", **wrong}, expect=422)
    n.send("ingest", expect=422, tenant_id="nobody", app_id="x")
    with n.db.tx(role="tenant_admin", tenant_id=n.tenant, actor="x") as cur:
        cur.execute("UPDATE usage_source SET confirmed_at = now(), confirmed_by = 'x', reason = 'x'")
        assert cur.rowcount == 0


def test_every_decision_is_in_the_audit_log(n):
    n.send("ingest")
    n.decide("confirm")
    n.decide("confirm")                                                           # changes nothing
    n.decide("allow", account=f"second-{n.id}")
    with n.db.tx(actor="test") as cur:
        cur.execute("SELECT actor, action FROM audit_log WHERE entity = 'usage_source'"
                    " AND new_row ->> 'tenant_id' = %s ORDER BY audit_id", (n.tenant,))
        assert [(r["actor"], r["action"]) for r in cur.fetchall()] == [
            (f"ingest-{n.id}", "INSERT"), (f"operator-{n.id}", "UPDATE"), (f"operator-{n.id}", "UPDATE")]


# ------------------------------------------------------------------ upgrade
def test_upgrade_keeps_existing_sources_and_accounts(database):
    from ctm import migrate
    files = sorted(migrate.migrations_dir().glob("*.sql"))
    schema = f"ctm_up_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(os.environ["CTM_TEST_DATABASE_URL"], autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
        try:
            c.execute(f"SET search_path = {schema}")
            c.execute("SELECT set_config('ctm.role', 'system', false), set_config('ctm.actor', 'test', false)")
            for f in (f for f in files if f.name < "0013"):
                c.execute("BEGIN")
                c.execute(f.read_text(encoding="utf-8"))
                c.execute("COMMIT")
            c.execute("""INSERT INTO tenant (tenant_id, name) VALUES ('t', 't');
                         INSERT INTO app (app_id, tenant_id, name) VALUES ('a', 't', 'a');
                         INSERT INTO deployment (deployment_id, model_name, valid_from) VALUES ('d', 'm', '2026-01-01');
                         INSERT INTO principal (principal_id, name, role, token_sha256, disabled) VALUES
                             ('one', 'x', 'ingest', 'x1', false), ('gone', 'x', 'ingest', 'x2', true), ('op', 'x', 'operator', 'x3', false);
                         INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, deployment_id, output_tokens, requests, source)
                             VALUES ('2026-11-01 10:00Z', '2026-11-01 11:00Z', 't', 'a', 'd', 100, 2, 'gateway')""")
            c.execute("SELECT ctm_basis_rebuild('-infinity', 'infinity')")
            seen = "SELECT usage_id, output_tokens, source, basis FROM billable_usage_interval"
            before = c.execute(seen).fetchall()
            c.execute("BEGIN")
            c.execute(next(f for f in files if f.name.startswith("0013")).read_text(encoding="utf-8"))
            c.execute("COMMIT")
            c.execute("SELECT ctm_basis_rebuild('-infinity', 'infinity')")
            assert c.execute(seen).fetchall() == before and len(before) == 1
            assert c.execute("SELECT source, confirmed_by FROM usage_source").fetchall() == [("gateway", "migration")]
            assert c.execute("SELECT principal_id FROM usage_source_account").fetchall() == [("one",)]
            # 0014 adds functions and changes no result
            c.execute("BEGIN")
            c.execute(next(f for f in files if f.name.startswith("0014")).read_text(encoding="utf-8"))
            c.execute("COMMIT")
            c.execute("SELECT ctm_basis_begin('2026-11-01 00:00Z', '2026-11-02 00:00Z')")
            assert c.execute("SELECT ctm_basis_resolve('2026-11-01 00:00Z', '2026-11-02 00:00Z', '{}', '{}', '{}')").fetchone() == (0,)
            assert c.execute(seen).fetchall() == before
        finally:
            c.execute(f"DROP SCHEMA {schema} CASCADE")

